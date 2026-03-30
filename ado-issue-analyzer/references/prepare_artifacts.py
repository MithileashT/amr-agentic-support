#!/usr/bin/env python3
from __future__ import annotations
"""Post-download artifact preparation.

Usage:
    python prepare_artifacts.py <attachments_dir>

Extracts all .tar.gz and .zip files, classifies artifacts by type,
parses versions.txt and links.txt, and prints a structured summary.
"""

import argparse
import json
import re
import subprocess
import sys
import tarfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path


def extract_tarballs(base_dir: Path) -> list[Path]:
    """Extract all .tar.gz files found anywhere under base_dir."""
    extracted = []
    for tgz in base_dir.rglob("*.tar.gz"):
        target = tgz.parent / tgz.stem.replace(".tar", "")
        target.mkdir(parents=True, exist_ok=True)
        try:
            with tarfile.open(tgz) as tf:
                tf.extractall(target, filter="data")
            extracted.append(target)
            print(f"  Extracted: {tgz.name} -> {target}")
        except Exception as e:
            print(f"  Failed to extract {tgz.name}: {e}", file=sys.stderr)
    return extracted


def extract_zips(base_dir: Path) -> list[Path]:
    """Extract all .zip files found anywhere under base_dir."""
    extracted = []
    for zf_path in base_dir.rglob("*.zip"):
        target = zf_path.parent / zf_path.stem
        target.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(zf_path) as zf:
                zf.extractall(target)
            extracted.append(target)
            print(f"  Extracted: {zf_path.name} -> {target}")
        except Exception as e:
            print(f"  Failed to extract {zf_path.name}: {e}", file=sys.stderr)
    return extracted


def classify_files(base_dir: Path) -> dict[str, list[str]]:
    """Classify all files under base_dir by type."""
    categories = {
        "sql_dumps": [],
        "rosbags": [],
        "logs": [],
        "versions_txt": [],
        "links_txt": [],
        "postmortem": [],
        "snapshots": [],
        "other": [],
    }

    for f in base_dir.rglob("*"):
        if not f.is_file():
            continue
        rel = str(f.relative_to(base_dir))
        name = f.name.lower()

        if name.endswith(".sql"):
            categories["sql_dumps"].append(rel)
        elif name.endswith(".bag") or name.endswith(".bag.active"):
            categories["rosbags"].append(rel)
        elif name == "versions.txt":
            categories["versions_txt"].append(rel)
        elif name == "links.txt":
            categories["links_txt"].append(rel)
        elif "postmortem" in name:
            categories["postmortem"].append(rel)
        elif "snapshot" in name or "api" in name:
            categories["snapshots"].append(rel)
        elif name.endswith((".log", ".txt")):
            categories["logs"].append(rel)
        elif not name.endswith(".tar.gz"):
            categories["other"].append(rel)

    return categories


def parse_versions_txt(path: Path) -> dict[str, str]:
    """Parse versions.txt for site, device, version, timestamp."""
    content = path.read_text()
    info = {}

    for pattern, key in [
        (r"Site:\s*(.+)", "site"),
        (r"Edge Device:\s*(.+)", "device"),
        (r"rr_oks Version:\s*(\S+)", "rr_oks_version"),
        (r"Timestamp:\s*(\d+)", "timestamp"),
    ]:
        match = re.search(pattern, content)
        if match:
            info[key] = match.group(1).strip()

    if "timestamp" in info:
        try:
            ts = int(info["timestamp"])
            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
            info["timestamp_human"] = dt.isoformat()
        except (ValueError, OSError):
            pass

    return info


def parse_links_txt(path: Path) -> dict[str, list[str]]:
    """Parse links.txt for shared URLs and Grafana links."""
    content = path.read_text()
    result = {
        "shared_urls": re.findall(r"https://gaapiserver[^\s]+/sharedurl/[^\s]+", content),
        "grafana_urls": re.findall(r"https://[^\s]*grafana[^\s]*", content),
    }
    return result


def main():
    parser = argparse.ArgumentParser(description="Prepare and classify downloaded artifacts")
    parser.add_argument("attachments_dir", type=Path, help="Base attachments directory")
    parser.add_argument("--json", action="store_true", help="Output as JSON instead of human-readable")
    args = parser.parse_args()

    base = args.attachments_dir
    if not base.exists():
        print(f"Error: {base} does not exist", file=sys.stderr)
        sys.exit(1)

    summary = {"base_dir": str(base)}

    # Extract archives
    print("## Extracting archives")
    extracted = extract_tarballs(base) + extract_zips(base)
    summary["extracted"] = [str(p) for p in extracted]

    # Classify files
    print("\n## Classifying artifacts")
    categories = classify_files(base)
    summary["artifacts"] = categories

    for cat, files in categories.items():
        if files:
            print(f"  {cat}: {len(files)} file(s)")
            for f in files[:5]:
                print(f"    - {f}")
            if len(files) > 5:
                print(f"    ... and {len(files) - 5} more")

    # Parse versions.txt
    for vtxt in categories.get("versions_txt", []):
        vpath = base / vtxt
        print(f"\n## versions.txt ({vtxt})")
        info = parse_versions_txt(vpath)
        summary["versions"] = info
        for k, v in info.items():
            print(f"  {k}: {v}")

    # Parse links.txt
    for ltxt in categories.get("links_txt", []):
        lpath = base / ltxt
        print(f"\n## links.txt ({ltxt})")
        links = parse_links_txt(lpath)
        summary["links"] = links
        print(f"  Shared URLs: {len(links['shared_urls'])}")
        print(f"  Grafana URLs: {len(links['grafana_urls'])}")

    # Component scoping hints
    print("\n## Scoping hints")
    hints = []
    if categories["rosbags"]:
        robot_bags = [f for f in categories["rosbags"] if "robot" in f.lower()]
        edge_bags = [f for f in categories["rosbags"] if "server" in f.lower() or "edge" in f.lower()]
        if robot_bags:
            hints.append(f"Robot bags available ({len(robot_bags)}): likely robot-side issue analysis possible")
        if edge_bags:
            hints.append(f"Edge bags available ({len(edge_bags)}): fleet/server-side analysis possible")
    if categories["sql_dumps"]:
        hints.append(f"DB dump(s) available ({len(categories['sql_dumps'])}): DB analysis possible")
    if categories["postmortem"] or categories["snapshots"]:
        pm_count = len(categories["postmortem"]) + len(categories["snapshots"])
        hints.append(f"Postmortem/snapshot files ({pm_count}): run load_snapshot.py for WMS/OWM state summary (no Docker needed)")
    if categories["logs"]:
        pg_logs = [f for f in categories["logs"] if "postgres" in f.lower() or "pg" in f.lower() or "db" in f.lower()]
        app_logs = [f for f in categories["logs"] if any(k in f.lower() for k in ("owm", "wms", "server", "station"))]
        hints.append(
            f"Log files ({len(categories['logs'])}): READ these for application errors and DB-level evidence. "
            f"Use log_anomaly.py --baseline for template novelty detection on ERROR/WARN patterns."
        )
        if pg_logs:
            hints.append(
                f"  PostgreSQL container logs ({len(pg_logs)}): {', '.join(pg_logs[:3])} — "
                f"CRITICAL for deadlock/lock-contention evidence. PG logs contain the DETAIL block "
                f"naming both SQL statements in a deadlock."
            )
        if app_logs:
            hints.append(f"  Application logs ({len(app_logs)}): {', '.join(app_logs[:3])}")
    csv_files = [f for f in base.rglob("*.csv") if f.is_file()]
    if csv_files:
        hints.append(f"CSV files ({len(csv_files)}): run analyze_csv.py for test data analysis")
    if not categories["rosbags"] and not categories["sql_dumps"] and not categories["postmortem"] and not categories["snapshots"] and not categories["logs"]:
        hints.append("No rosbags, DB dumps, or snapshots — analysis limited to ticket + Slack context")
    summary["hints"] = hints
    for h in hints:
        print(f"  - {h}")

    if args.json:
        print("\n" + json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
