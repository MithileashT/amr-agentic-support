#!/usr/bin/env python3
"""Load and summarize OKS postmortem snapshot JSON files.

Usage: python3 load_snapshot.py <postmortem_root>

Postmortem root is the directory containing owm_snapshot/ and wms_snapshot/,
typically: /tmp/ado_issue_<ID>/postmortem_<name>/tmp/oks_post_mortem/opm_<timestamp>/

Summarizes: container descriptors, container inventories, operations, flows.
"""
import glob
import json
import os
import sys
from collections import Counter


def load_snapshot(path: str) -> list:
    """Load OKS snapshot JSON, handling both WMS and OWM formats.

    WMS: {"items": [...], "total": N, "page": 1, "size": 100}
    OWM: [{"items": [...], "total": N, "page": 1, "size": N, "pages": 1}, ...]
    """
    with open(path) as f:
        data = json.load(f)
    if isinstance(data, list):
        items = []
        for page in data:
            if isinstance(page, dict) and "items" in page:
                items.extend(page["items"])
            else:
                items.append(page)
        return items
    if isinstance(data, dict):
        return data.get("items", [data])
    return data


def find_postmortem_root(base_dir: str) -> str:
    """Find the opm_* directory inside a postmortem extraction."""
    pattern = os.path.join(base_dir, "**", "opm_*")
    matches = glob.glob(pattern, recursive=True)
    dirs = [m for m in matches if os.path.isdir(m)]
    if dirs:
        return dirs[0]
    return base_dir


def summarize_container_descriptors(root: str):
    """Summarize container types with dimensions."""
    path = os.path.join(root, "wms_snapshot", "containerDescriptors.json")
    if not os.path.exists(path):
        print("  containerDescriptors.json not found")
        return
    descriptors = load_snapshot(path)
    print(f"\n  Container Descriptors ({len(descriptors)}):")
    for d in descriptors:
        name = d.get("name", "?")
        l, w, h = float(d.get("length", 0)), float(d.get("width", 0)), float(d.get("height", 0))
        sub_l = d.get("subDivisionLength", 1)
        sub_w = d.get("subDivisionWidth", 1)
        partitions = sub_l * sub_w
        total_vol = l * w * h
        part_vol = total_vol / partitions if partitions > 0 else 0
        max_card = d.get("maxCardinalityPerPartition", "null")
        print(
            f"    {name}: {l:.0f}x{w:.0f}x{h:.0f}mm, "
            f"{sub_l}x{sub_w}={partitions} partitions, "
            f"partition_vol={part_vol:,.0f}mm³, "
            f"maxCardinality={max_card}"
        )


def summarize_operations(root: str):
    """Summarize OWM operations by kind and status."""
    path = os.path.join(root, "owm_snapshot", "operations.json")
    if not os.path.exists(path):
        print("  operations.json not found")
        return
    ops = load_snapshot(path)
    by_kind_status = Counter()
    for op in ops:
        kind = op.get("kind", "?")
        status = op.get("status", "?")
        by_kind_status[(kind, status)] += 1
    print(f"\n  Operations ({len(ops)} total):")
    for (kind, status), count in sorted(by_kind_status.items()):
        print(f"    {kind} / {status}: {count}")


def summarize_flows(root: str):
    """Summarize OWM flows."""
    path = os.path.join(root, "owm_snapshot", "flows.json")
    if not os.path.exists(path):
        print("  flows.json not found")
        return
    flows = load_snapshot(path)
    print(f"\n  Flows ({len(flows)} total):")
    for flow in flows:
        kind = flow.get("kind", "?")
        status = flow.get("status", "?")
        print(f"    {kind}: {status}")


def main():
    base_dir = sys.argv[1] if len(sys.argv) > 1 else "."

    # Auto-find opm_* root if user passes extraction directory
    root = find_postmortem_root(base_dir)
    print(f"Postmortem root: {root}")

    summarize_container_descriptors(root)
    summarize_operations(root)
    summarize_flows(root)


if __name__ == "__main__":
    main()
