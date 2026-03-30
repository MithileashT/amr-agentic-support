#!/usr/bin/env python3
from __future__ import annotations
from html import parser
"""Azure DevOps attachment downloader for Rapyuta Robotics.

Usage:
    python ado_download.py <work_item_id> [--out DIR]

Downloads all attachments from an Azure DevOps work item.
PAT is read from ADO_PAT env var or ~/.ado_pat file.
"""

import argparse
import base64
import json
import os
import sys
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ORG = "rapyuta-robotics"
API_VERSION = "7.0"
BASE_URL = f"https://dev.azure.com/{ORG}"

PAT_FILE = Path.home() / ".ado_pat"


def get_pat() -> str:
    pat = os.environ.get("ADO_PAT", "").strip()
    if pat:
        return pat
    if PAT_FILE.exists():
        return PAT_FILE.read_text().strip()
    print("Error: No PAT found. Set ADO_PAT env var or put it in ~/.ado_pat", file=sys.stderr)
    sys.exit(1)


def auth_header(pat: str) -> str:
    token = base64.b64encode(f":{pat}".encode()).decode()
    return f"Basic {token}"


def api_get(url: str, pat: str) -> dict:
    req = Request(url)
    req.add_header("Authorization", auth_header(pat))
    req.add_header("Accept", "application/json")
    with urlopen(req) as resp:
        return json.loads(resp.read())


def download_file(url: str, pat: str, dest: Path) -> Path:
    req = Request(url)
    req.add_header("Authorization", auth_header(pat))
    with urlopen(req) as resp:
        dest.write_bytes(resp.read())
    return dest


def get_work_item(project: str, work_item_id: int, pat: str) -> dict:
    url = f"{BASE_URL}/{project}/_apis/wit/workitems/{work_item_id}?$expand=all&api-version={API_VERSION}"
    return api_get(url, pat)


def get_attachments(work_item: dict) -> list[dict]:
    attachments = []
    for rel in work_item.get("relations", []):
        if rel.get("rel") == "AttachedFile":
            attachments.append({
                "name": rel["attributes"]["name"],
                "url": rel["url"],
                "size": rel["attributes"].get("resourceSize", 0),
            })
    return attachments


def download_attachments(project: str, work_item_id: int, out_dir: Path, pat: str) -> list[Path]:
    """Download all attachments from a work item. Returns list of saved file paths."""
    wi = get_work_item(project, work_item_id, pat)
    attachments = get_attachments(wi)

    if not attachments:
        print(f"No attachments found on work item {work_item_id}")
        return []

    out_dir.mkdir(parents=True, exist_ok=True)
    downloaded = []

    for att in attachments:
        dest = out_dir / att["name"]
        dl_url = att["url"] + f"?fileName={att['name']}&download=true&api-version={API_VERSION}"
        try:
            download_file(dl_url, pat, dest)
            print(f"  Downloaded: {att['name']} ({att['size']} bytes) -> {dest}")
            downloaded.append(dest)
        except HTTPError as e:
            print(f"  Failed: {att['name']} - {e}", file=sys.stderr)

    return downloaded


def main():
    parser = argparse.ArgumentParser(description="Download attachments from an ADO work item")
    parser.add_argument("work_item_id", type=int, help="Work item ID")
    parser.add_argument("--project", default=os.environ.get("ADO_PROJECT", "Oks"), help="ADO project name (default: Oks, override with ADO_PROJECT env var)")    
    parser.add_argument("--out", default=None, help="Output directory (default: ./attachments/<work_item_id>)")
    args = parser.parse_args()

    pat = get_pat()
    out_dir = Path(args.out) if args.out else Path("attachments") / str(args.work_item_id)

    print(f"Fetching work item {args.work_item_id} from {args.project}...")
    downloaded = download_attachments(args.project, args.work_item_id, out_dir, pat)
    print(f"\n{len(downloaded)} file(s) downloaded to {out_dir}")


if __name__ == "__main__":
    main()
