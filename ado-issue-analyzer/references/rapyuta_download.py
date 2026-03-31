#!/usr/bin/env python3
from __future__ import annotations
"""Rapyuta shared link downloader.

Usage:
    python rapyuta_download.py <url> [<url> ...] [--out DIR]
    python rapyuta_download.py --file links.txt [--out DIR]
    python rapyuta_download.py --console-url <console_url> [--out DIR]

Downloads files from gaapiserver shared URLs or console.rapyuta.io device upload URLs.

Console URL format:
    https://console.rapyuta.io/devices/<device_id>/manage?org=<org>&p=<project>&logId=<file_id>

Token resolution order:
  1. RAPYUTA_TOKEN env var
  2. ~/.config/rio-cli/config.json (auth_token field from rio CLI)
  3. ~/.rapyuta_token file
If none found, exits with error asking user to run `rio auth login`.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
from urllib.error import HTTPError

TOKEN_FILE = Path.home() / ".rapyuta_token"
RIO_CONFIG_FILE = Path.home() / ".config" / "rio-cli" / "config.json"


class _SafeAuthRedirectHandler(HTTPRedirectHandler):
    """Strip Authorization header when redirecting to a different domain."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is None:
            return None
        old_host = urlparse(req.full_url).hostname
        new_host = urlparse(newurl).hostname
        if old_host != new_host:
            new_req.remove_header("Authorization")
        return new_req


_opener = build_opener(_SafeAuthRedirectHandler)


def get_rio_config() -> dict:
    """Load rio CLI config and return auth_token, organization_id, project_id."""
    result = {"auth_token": "", "organization_id": "", "project_id": ""}

    # 1. Environment variables
    result["auth_token"] = os.environ.get("RAPYUTA_TOKEN", "").strip()
    result["organization_id"] = os.environ.get("RAPYUTA_ORGANIZATION", "").strip()
    result["project_id"] = os.environ.get("RAPYUTA_PROJECT", "").strip()

    # 2. rio CLI config (preferred — set by `rio auth login`)
    if RIO_CONFIG_FILE.exists():
        try:
            config = json.loads(RIO_CONFIG_FILE.read_text())
            if not result["auth_token"]:
                result["auth_token"] = config.get("auth_token", "").strip()
            if not result["organization_id"]:
                result["organization_id"] = config.get("organization_id", "").strip()
            if not result["project_id"]:
                result["project_id"] = config.get("project_id", "").strip()
        except (json.JSONDecodeError, KeyError):
            pass

    # 3. Legacy token file (token only)
    if not result["auth_token"] and TOKEN_FILE.exists():
        result["auth_token"] = TOKEN_FILE.read_text().strip()

    if not result["auth_token"]:
        print("Error: No Rapyuta token found. Run `rio auth login` to authenticate.", file=sys.stderr)
        sys.exit(1)

    return result


def get_token() -> str:
    return get_rio_config()["auth_token"]


def download_shared_url(url: str, token: str, dest: Path, organization: str = "", project: str = "") -> Path:
    req = Request(url)
    req.add_header("Authorization", f"Bearer {token}")
    if organization:
        req.add_header("organization", organization)
    if project:
        req.add_header("project", project)
    with _opener.open(req) as resp:
        # try to get filename from Content-Disposition header
        cd = resp.headers.get("Content-Disposition", "")
        if "filename=" in cd:
            match = re.search(r'filename="?([^";]+)"?', cd)
            if match:
                fname = match.group(1)
                dest = dest.parent / fname

        dest.write_bytes(resp.read())
    return dest


def extract_shared_urls(text: str) -> list[str]:
    """Extract gaapiserver shared URLs from text."""
    return re.findall(r'https://gaapiserver[^\s]+/sharedurl/[^\s]+', text)


def extract_console_urls(text: str) -> list[str]:
    """Extract console.rapyuta.io device upload URLs from text."""
    return re.findall(
        r'https://console\.rapyuta\.io/devices/[0-9a-f-]+/manage\?[^\s<>"]+logId=fileupload-[^\s<>"]+',
        text,
    )


def parse_console_url(url: str) -> dict:
    """Parse a console.rapyuta.io device upload URL into components.

    Returns dict with keys: device_id, log_id, org_id, project_id.
    Raises ValueError if the URL doesn't match the expected format.
    """
    parsed = urlparse(url)
    if parsed.hostname != "console.rapyuta.io":
        raise ValueError(f"Not a console.rapyuta.io URL: {url}")

    # Path: /devices/<device_id>/manage
    path_match = re.match(r'/devices/([0-9a-f-]+)/manage', parsed.path)
    if not path_match:
        raise ValueError(f"Cannot extract device_id from URL path: {parsed.path}")

    device_id = path_match.group(1)
    params = parse_qs(parsed.query)

    log_id = params.get("logId", [None])[0]
    if not log_id:
        raise ValueError(f"No logId parameter in URL: {url}")

    org_id = params.get("org", [None])[0] or ""
    project_id = params.get("p", [None])[0] or ""

    return {
        "device_id": device_id,
        "log_id": log_id,
        "org_id": org_id,
        "project_id": project_id,
    }


def download_console_url(url: str, token: str, dest_dir: Path,
                          org_override: str = "", project_override: str = "") -> Path:
    """Download a file from a console.rapyuta.io device upload URL.

    Uses the Rapyuta v2 API (matching rio CLI behavior):
      1. GET https://api.rapyuta.io/v2/devices/<device_id>/fileuploads/<log_id>/download/
         → returns JSON with a signed "url" field
      2. Download the file from the signed URL

    Project/org from the console URL are preferred over rio config defaults,
    since devices belong to specific projects and the rio config may point
    to a different project.
    """
    parts = parse_console_url(url)
    device_id = parts["device_id"]
    log_id = parts["log_id"]
    # Prefer URL-embedded project/org (device-specific) over rio config defaults
    org_id = parts["org_id"] or org_override
    project_id = parts["project_id"] or project_override

    # Step 1: Get signed download URL via v2 API
    api_url = (
        f"https://api.rapyuta.io"
        f"/v2/devices/{device_id}"
        f"/fileuploads/{log_id}/download/"
    )

    req = Request(api_url)
    req.add_header("Authorization", f"Bearer {token}")
    if org_id:
        req.add_header("organizationguid", org_id)
    if project_id:
        req.add_header("project", project_id)

    with urlopen(req) as resp:
        signed_resp = json.loads(resp.read())

    signed_url = signed_resp.get("url")
    if not signed_url:
        raise ValueError(f"No download URL in API response for {log_id}")

    # Step 2: Download file from signed URL (no auth needed — URL is pre-signed)
    dest_dir.mkdir(parents=True, exist_ok=True)

    dl_req = Request(signed_url)
    with _opener.open(dl_req) as resp:
        # Try to get filename from Content-Disposition header
        cd = resp.headers.get("Content-Disposition", "")
        fname = log_id  # fallback
        if "filename=" in cd:
            match = re.search(r'filename="?([^";]+)"?', cd)
            if match:
                fname = match.group(1)

        dest = dest_dir / fname
        dest.write_bytes(resp.read())

    size = dest.stat().st_size
    print(f"  Downloaded: {dest.name} ({size:,} bytes) -> {dest}")
    return dest


def download_console_urls(urls: list[str], rio_config: dict, out_dir: Path) -> list[Path]:
    """Download multiple console.rapyuta.io device upload URLs."""
    out_dir.mkdir(parents=True, exist_ok=True)
    downloaded = []

    for url in urls:
        try:
            saved = download_console_url(
                url, rio_config["auth_token"], out_dir,
                org_override=rio_config.get("organization_id", ""),
                project_override=rio_config.get("project_id", ""),
            )
            downloaded.append(saved)
        except (HTTPError, ValueError) as e:
            print(f"  Failed: {url} - {e}", file=sys.stderr)

    return downloaded
    """Parse a links.txt attachment and download all shared URLs."""
    content = links_file.read_text()
    urls = extract_shared_urls(content)

    if not urls:
        print(f"No shared URLs found in {links_file}")
        return []

    out_dir.mkdir(parents=True, exist_ok=True)
    downloaded = []

    for url in urls:
        # derive a filename from the URL slug
        slug = url.rstrip("/").split("/")[-1]
        dest = out_dir / slug
        try:
            saved = download_shared_url(
                url, rio_config["auth_token"], dest,
                organization=rio_config.get("organization_id", ""),
                project=rio_config.get("project_id", ""),
            )
            size = saved.stat().st_size
            print(f"  Downloaded: {saved.name} ({size:,} bytes) -> {saved}")
            downloaded.append(saved)
        except HTTPError as e:
            print(f"  Failed: {url} - {e}", file=sys.stderr)

    return downloaded


def download_urls(urls: list[str], rio_config: dict, out_dir: Path) -> list[Path]:
    """Download a list of shared URLs."""
    out_dir.mkdir(parents=True, exist_ok=True)
    downloaded = []

    for url in urls:
        slug = url.rstrip("/").split("/")[-1]
        dest = out_dir / slug
        try:
            saved = download_shared_url(
                url, rio_config["auth_token"], dest,
                organization=rio_config.get("organization_id", ""),
                project=rio_config.get("project_id", ""),
            )
            size = saved.stat().st_size
            print(f"  Downloaded: {saved.name} ({size:,} bytes) -> {saved}")
            downloaded.append(saved)
        except HTTPError as e:
            print(f"  Failed: {url} - {e}", file=sys.stderr)

    return downloaded


def main():
    parser = argparse.ArgumentParser(description="Download files from Rapyuta shared URLs or console device uploads")
    parser.add_argument("urls", nargs="*", help="Shared URLs to download")
    parser.add_argument("--file", type=Path, help="A links.txt file to parse for shared URLs")
    parser.add_argument("--console-url", dest="console_urls", action="append", default=[],
                        help="Console.rapyuta.io device upload URL(s) to download (repeatable)")
    parser.add_argument("--out", type=Path, default=Path("downloads"), help="Output directory (default: ./downloads)")
    args = parser.parse_args()

    if not args.urls and not args.file and not args.console_urls:
        parser.print_help()
        sys.exit(1)

    rio_config = get_rio_config()
    total_downloaded = []

    if args.console_urls:
        print(f"Downloading {len(args.console_urls)} console device upload(s)...")
        total_downloaded.extend(download_console_urls(args.console_urls, rio_config, args.out))

    if args.file:
        print(f"Parsing {args.file} for shared URLs...")
        total_downloaded.extend(download_from_links_file(args.file, rio_config, args.out))

    if args.urls:
        print(f"Downloading {len(args.urls)} shared URL(s)...")
        total_downloaded.extend(download_urls(args.urls, rio_config, args.out))

    print(f"\n{len(total_downloaded)} file(s) downloaded to {args.out}")


if __name__ == "__main__":
    main()
