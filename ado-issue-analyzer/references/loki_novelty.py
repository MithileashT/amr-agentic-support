#!/usr/bin/env python3
"""Fetch Loki logs and run template novelty detection — no LLM context needed.

Queries Loki directly via the Grafana datasource proxy API, downloads both
incident and baseline windows, and runs severity-filtered template novelty
detection locally via log_anomaly.run_template_novelty().

Usage:
    python3 loki_novelty.py \\
        --logql '{hostname="edge01", deployment_name="owm_v2"}' \\
        --incident-start 2026-03-18T07:30:00Z \\
        --incident-end   2026-03-18T07:40:00Z \\
        [--baseline-start 2026-03-17T07:30:00Z] \\
        [--baseline-end   2026-03-17T07:40:00Z] \\
        [--datasource-uid d2f812f6-...] \\
        [--limit 5000] \\
        [--no-severity-filter]

If --baseline-start/end are omitted, defaults to 24h before incident window.

Environment:
    GRAFANA_URL                     Grafana instance URL (e.g. https://oks-dashboards.rapyuta.io)
    GRAFANA_SERVICE_ACCOUNT_TOKEN   Grafana service account token for API auth
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

# Import shared analysis logic from log_anomaly
from log_anomaly import (
    extract_log_level,
    run_template_novelty,
    _normalize_message,
    _ERROR_LEVELS,
)

try:
    import httpx

    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False
    import urllib.request
    import ssl


# ---------------------------------------------------------------------------
# Grafana / Loki HTTP client
# ---------------------------------------------------------------------------


def _grafana_env() -> tuple[str, str]:
    url = os.environ.get("GRAFANA_URL", "").rstrip("/")
    token = os.environ.get("GRAFANA_SERVICE_ACCOUNT_TOKEN", "")
    if not url or not token:
        print(
            "Error: GRAFANA_URL and GRAFANA_SERVICE_ACCOUNT_TOKEN must be set.",
            file=sys.stderr,
        )
        sys.exit(1)
    return url, token


def _rfc3339_to_ns(ts: str) -> int:
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return int(dt.timestamp() * 1e9)


def _extract_message(raw_line: str) -> str:
    """Extract clean log message from OTLP-wrapped or plain log lines."""
    try:
        outer = json.loads(raw_line)
        log_text = outer.get("body", {}).get("log", raw_line)
    except (json.JSONDecodeError, AttributeError):
        log_text = raw_line
    return re.sub(r"\x1b\[[0-9;]*m", "", log_text).strip()


def query_loki(
    grafana_url: str,
    token: str,
    datasource_uid: str,
    logql: str,
    start: str,
    end: str,
    limit: int = 5000,
) -> list[dict]:
    """Query Loki via Grafana datasource proxy and return parsed log entries.

    Returns entries compatible with log_anomaly's expected format:
    [{"timestamp_ns": int, "message": str, "labels": dict}, ...]
    """
    start_ns = _rfc3339_to_ns(start)
    end_ns = _rfc3339_to_ns(end)

    api_url = (
        f"{grafana_url}/api/datasources/proxy/uid/{datasource_uid}"
        f"/loki/api/v1/query_range"
        f"?query={quote(logql)}"
        f"&start={start_ns}&end={end_ns}"
        f"&limit={limit}&direction=forward"
    )

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }

    if HAS_HTTPX:
        resp = httpx.get(api_url, headers=headers, timeout=120)
        resp.raise_for_status()
        data = resp.json()
    else:
        req = urllib.request.Request(api_url, headers=headers)
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, context=ctx, timeout=120) as resp:
            data = json.loads(resp.read())

    entries = []
    for stream in data.get("data", {}).get("result", []):
        labels = stream.get("stream", {})
        for ts_str, line in stream.get("values", []):
            ts_ns = int(ts_str)
            msg = _extract_message(line)
            if msg:
                entries.append(
                    {"timestamp_ns": ts_ns, "message": msg, "labels": labels}
                )
    return entries


# ---------------------------------------------------------------------------
# Datasource UID discovery
# ---------------------------------------------------------------------------

_DEFAULT_LOKI_UIDS = {
    "jp": "d2f812f6-54b1-4866-b807-9c0ee014a0b3",
    "staging": "ec07575a-6ac9-491b-91b3-ea0654e1e04a",
}


def _discover_datasource_uid(grafana_url: str, token: str) -> str | None:
    """Try known UIDs, fall back to API discovery."""
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    api_url = f"{grafana_url}/api/datasources"
    try:
        if HAS_HTTPX:
            resp = httpx.get(api_url, headers=headers, timeout=30)
            resp.raise_for_status()
            datasources = resp.json()
        else:
            req = urllib.request.Request(api_url, headers=headers)
            ctx = ssl.create_default_context()
            with urllib.request.urlopen(req, context=ctx, timeout=30) as resp:
                datasources = json.loads(resp.read())
        for ds in datasources:
            if ds.get("type") == "loki":
                return ds["uid"]
    except Exception as exc:
        print(f"Warning: datasource discovery failed: {exc}", file=sys.stderr)
    return None


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch Loki logs and run template novelty detection"
    )
    parser.add_argument("--logql", required=True, help="LogQL stream selector")
    parser.add_argument(
        "--incident-start", required=True, help="Incident window start (RFC3339)"
    )
    parser.add_argument(
        "--incident-end", required=True, help="Incident window end (RFC3339)"
    )
    parser.add_argument("--baseline-start", default=None, help="Baseline start (RFC3339). Default: 24h before incident.")
    parser.add_argument("--baseline-end", default=None, help="Baseline end (RFC3339). Default: 24h before incident.")
    parser.add_argument("--datasource-uid", default=None, help="Loki datasource UID. Default: auto-discover.")
    parser.add_argument("--limit", type=int, default=5000, help="Max log entries per window (default: 5000)")
    parser.add_argument("--no-severity-filter", action="store_true", help="Compare ALL templates, not just ERROR/WARN/FATAL.")
    args = parser.parse_args()

    grafana_url, token = _grafana_env()

    # Resolve datasource UID
    ds_uid = args.datasource_uid or _DEFAULT_LOKI_UIDS.get("jp")
    if not ds_uid:
        ds_uid = _discover_datasource_uid(grafana_url, token)
    if not ds_uid:
        print("Error: could not determine Loki datasource UID.", file=sys.stderr)
        sys.exit(1)

    # Default baseline: 24h before incident
    if not args.baseline_start or not args.baseline_end:
        i_start = datetime.fromisoformat(args.incident_start.replace("Z", "+00:00"))
        i_end = datetime.fromisoformat(args.incident_end.replace("Z", "+00:00"))
        b_start = (i_start - timedelta(hours=24)).isoformat()
        b_end = (i_end - timedelta(hours=24)).isoformat()
    else:
        b_start = args.baseline_start
        b_end = args.baseline_end

    # Fetch logs
    print(f"Fetching incident logs: {args.incident_start} → {args.incident_end}", file=sys.stderr)
    incident = query_loki(grafana_url, token, ds_uid, args.logql, args.incident_start, args.incident_end, args.limit)
    print(f"  → {len(incident)} entries", file=sys.stderr)

    print(f"Fetching baseline logs: {b_start} → {b_end}", file=sys.stderr)
    baseline = query_loki(grafana_url, token, ds_uid, args.logql, b_start, b_end, args.limit)
    print(f"  → {len(baseline)} entries", file=sys.stderr)

    # Run shared novelty detection from log_anomaly
    result = run_template_novelty(
        incident, baseline, severity_filter=not args.no_severity_filter
    )
    result["logql"] = args.logql
    result["incident_window"] = f"{args.incident_start} → {args.incident_end}"
    result["baseline_window"] = f"{b_start} → {b_end}"

    json.dump(result, sys.stdout, indent=2)
    print()
    sys.exit(0 if result["novel_templates"] else 2)


if __name__ == "__main__":
    main()
