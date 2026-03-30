#!/usr/bin/env python3
"""Filtered Loki label discovery via Grafana datasource proxy.

The Grafana MCP `list_loki_label_values` tool has no filter parameter,
so it returns ALL values across the entire datasource.  This script
uses the Loki `/label/{name}/values?query={selector}` endpoint through
Grafana's proxy, which correctly filters by stream selector.

Usage examples:
    # List all hostnames at a site
    python3 loki_discovery.py --label hostname --site isdsig001

    # List deployment_names for a specific AMR
    python3 loki_discovery.py --label deployment_name --site isdsig001 --hostname amr21

    # List all sites in a datasource
    python3 loki_discovery.py --label site

    # Use a specific datasource (default: JP prod)
    python3 loki_discovery.py --label hostname --site skourw001 --uid yodxs7y4k

    # Custom time range (default: 24h)
    python3 loki_discovery.py --label hostname --site isdsig001 --hours 168

    # JSON output for piping
    python3 loki_discovery.py --label hostname --site isdsig001 --json

Environment:
    GRAFANA_URL                       Grafana base URL
    GRAFANA_SERVICE_ACCOUNT_TOKEN     Service account token

    Or provide --url / --token on the command line.
    Falls back to .env in the workspace root if env vars are not set.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

# ── Env loading ─────────────────────────────────────────────────────────────

def _load_dotenv() -> None:
    """Best-effort load of .env from workspace root (no dependency)."""
    for candidate in (
        Path(__file__).resolve().parents[2] / ".env",   # investigation/.env
        Path.cwd() / ".env",
    ):
        if candidate.is_file():
            with open(candidate) as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, _, val = line.partition("=")
                    os.environ.setdefault(key.strip(), val.strip())
            break

# ── Constants ───────────────────────────────────────────────────────────────

DATASOURCE_UIDS = {
    "jp":      "yodxs7y4k",
    "us":      "c022f58f-b3ba-4c49-8300-bdf9e7a405c6",
    "staging": "Y46O2dL4k",
}

DEFAULT_UID = DATASOURCE_UIDS["jp"]
TIMEOUT = 15
DANGEROUS_CHARS = re.compile(r"[{}|\\`]")

# ── Helpers ─────────────────────────────────────────────────────────────────

def _sanitize(value: str, field: str) -> str:
    if DANGEROUS_CHARS.search(value):
        print(f"ERROR: invalid characters in {field}: {value!r}", file=sys.stderr)
        sys.exit(1)
    return value.strip()


def label_values(
    grafana_url: str,
    token: str,
    datasource_uid: str,
    label: str,
    matchers: dict[str, str] | None = None,
    hours: int = 24,
) -> list[str]:
    """Fetch filtered label values through the Grafana datasource proxy."""
    # Build stream selector
    parts = []
    for k, v in (matchers or {}).items():
        parts.append(f'{k}="{_sanitize(v, k)}"')
    selector = "{" + ", ".join(parts) + "}" if parts else ""

    now = int(time.time())
    params: dict[str, str] = {
        "start": str(now - hours * 3600),
        "end":   str(now),
    }
    if selector:
        params["query"] = selector

    url = (
        f"{grafana_url.rstrip('/')}/api/datasources/proxy/uid/"
        f"{datasource_uid}/loki/api/v1/label/{label}/values"
    )

    resp = requests.get(
        url,
        headers={"Authorization": f"Bearer {token}"},
        params=params,
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    body = resp.json()
    if body.get("status") != "success":
        print(f"Loki returned non-success: {body}", file=sys.stderr)
        return []
    return sorted(body.get("data", []))


# ── CLI ─────────────────────────────────────────────────────────────────────

def main() -> None:
    _load_dotenv()

    parser = argparse.ArgumentParser(
        description="Filtered Loki label discovery via Grafana proxy."
    )
    parser.add_argument("--label", required=True,
                        help="Label name to discover (hostname, site, deployment_name, ...)")
    parser.add_argument("--site", default=None,
                        help="Filter by site label")
    parser.add_argument("--hostname", default=None,
                        help="Filter by hostname label")
    parser.add_argument("--deployment", default=None,
                        help="Filter by deployment_name label")
    parser.add_argument("--uid", default=None,
                        help=f"Datasource UID (default: JP prod). "
                             f"Shortcuts: {', '.join(DATASOURCE_UIDS.keys())}")
    parser.add_argument("--hours", type=int, default=24,
                        help="Lookback window in hours (default: 24)")
    parser.add_argument("--json", action="store_true", dest="json_output",
                        help="Output as JSON array")
    parser.add_argument("--url", default=None,
                        help="Grafana URL (default: $GRAFANA_URL)")
    parser.add_argument("--token", default=None,
                        help="Service account token (default: $GRAFANA_SERVICE_ACCOUNT_TOKEN)")
    args = parser.parse_args()

    grafana_url = args.url or os.environ.get("GRAFANA_URL", "")
    token = args.token or os.environ.get("GRAFANA_SERVICE_ACCOUNT_TOKEN", "")

    if not grafana_url or not token:
        print(
            "ERROR: GRAFANA_URL and GRAFANA_SERVICE_ACCOUNT_TOKEN must be set "
            "(via env, .env, or --url/--token).",
            file=sys.stderr,
        )
        sys.exit(1)

    # Resolve datasource UID
    uid = args.uid or DEFAULT_UID
    uid = DATASOURCE_UIDS.get(uid, uid)   # allow shortcut names

    # Build matchers from CLI flags
    matchers: dict[str, str] = {}
    if args.site:
        matchers["site"] = args.site
    if args.hostname:
        matchers["hostname"] = args.hostname
    if args.deployment:
        matchers["deployment_name"] = args.deployment

    try:
        values = label_values(grafana_url, token, uid, args.label, matchers, args.hours)
    except requests.exceptions.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else "?"
        body = exc.response.text[:300] if exc.response is not None else ""
        print(f"ERROR: HTTP {status} — {body}", file=sys.stderr)
        sys.exit(1)
    except requests.exceptions.ConnectionError:
        print(f"ERROR: Cannot reach Grafana at {grafana_url}", file=sys.stderr)
        sys.exit(1)
    except requests.exceptions.Timeout:
        print("ERROR: Request timed out", file=sys.stderr)
        sys.exit(1)

    if args.json_output:
        print(json.dumps(values))
    else:
        print(f"Found {len(values)} values for label '{args.label}'")
        if matchers:
            print(f"  Filter: {matchers}")
        print(f"  Datasource: {uid}")
        print(f"  Lookback: {args.hours}h")
        print()
        for v in values:
            print(f"  {v}")


if __name__ == "__main__":
    main()
