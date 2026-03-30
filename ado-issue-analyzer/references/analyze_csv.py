#!/usr/bin/env python3
"""Analyze OKS test case CSV files (containers, inventory, item_master).

Usage: python3 analyze_csv.py <directory> [test_case_prefix]

Examples:
    python3 analyze_csv.py /tmp/ado_issue_93562              # analyze all tc_* CSVs
    python3 analyze_csv.py /tmp/ado_issue_93562 tc_001_001   # analyze specific test case
"""
import csv
import glob
import os
import sys
from collections import defaultdict


def load_items(path: str) -> dict:
    """Load item master CSV → {item_code: {dims, vol}}."""
    items = {}
    with open(path) as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames
        print(f"  Item master headers: {headers}")
        for row in reader:
            length = int(row["Item length"])
            width = int(row["Item width"])
            height = int(row["Item height"])
            vol = length * width * height
            items[row["Item code"]] = {
                "dims": f"{length}x{width}x{height}",
                "vol": vol,
            }
    return items


def load_inventory(path: str, items: dict) -> dict:
    """Load inventory CSV → {container: {partition: [{item, qty, vol}]}}."""
    containers = defaultdict(lambda: defaultdict(list))
    with open(path) as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames
        print(f"  Inventory headers: {headers}")
        for row in reader:
            item_code = row["Item code"]
            qty = int(row["Inventory quantity"])
            item_vol = items.get(item_code, {}).get("vol", 0)
            total_vol = item_vol * qty
            # Column names may vary — try common variants
            container = row.get("Inventory container") or row.get("Container name")
            partition = row.get("Inventory index") or row.get("Inventory partition index")
            containers[container][partition].append(
                {
                    "item": item_code,
                    "qty": qty,
                    "item_vol": item_vol,
                    "total_vol": total_vol,
                }
            )
    return dict(containers)


def load_containers_csv(path: str) -> dict:
    """Load containers CSV → {container_name: {descriptor, barcode}}."""
    result = {}
    with open(path) as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames
        print(f"  Containers headers: {headers}")
        for row in reader:
            name = row.get("Container name") or row.get("Name")
            result[name] = {k: v for k, v in row.items()}
    return result


def analyze_test_case(directory: str, prefix: str):
    """Analyze a single test case by prefix (e.g., tc_001_001)."""
    print(f"\n{'='*60}")
    print(f"Test Case: {prefix}")
    print(f"{'='*60}")

    item_master = os.path.join(directory, f"{prefix}_item_master.csv")
    inventory = os.path.join(directory, f"{prefix}_inventory.csv")
    containers = os.path.join(directory, f"{prefix}_containers.csv")

    if not os.path.exists(item_master):
        print(f"  WARNING: {item_master} not found — skipping")
        return

    items = load_items(item_master)
    print(f"\n  Items: {len(items)} unique")
    for code, info in sorted(items.items()):
        print(f"    {code}: {info['dims']}mm  vol={info['vol']:,}mm³")

    if os.path.exists(inventory):
        inv = load_inventory(inventory, items)
        print(f"\n  Containers with inventory: {len(inv)}")
        for cname in sorted(inv.keys()):
            partitions = inv[cname]
            total_vol = sum(entry["total_vol"] for plist in partitions.values() for entry in plist)
            print(f"\n  {cname} (total vol={total_vol:,}mm³):")
            for pidx in sorted(partitions.keys(), key=lambda x: int(x)):
                entries = partitions[pidx]
                p_vol = sum(e["total_vol"] for e in entries)
                items_str = ", ".join(f'{e["item"]} qty={e["qty"]}' for e in entries)
                print(f"    P{pidx}: {items_str}  (vol={p_vol:,}mm³)")

    if os.path.exists(containers):
        cont = load_containers_csv(containers)
        print(f"\n  Container definitions: {len(cont)}")
        for name, info in sorted(cont.items()):
            desc = info.get("Container descriptor", info.get("Descriptor", "?"))
            print(f"    {name}: descriptor={desc}")


def main():
    directory = sys.argv[1] if len(sys.argv) > 1 else "."
    specific_prefix = sys.argv[2] if len(sys.argv) > 2 else None

    if specific_prefix:
        analyze_test_case(directory, specific_prefix)
    else:
        # Auto-discover test case prefixes from *_item_master.csv files
        pattern = os.path.join(directory, "tc_*_item_master.csv")
        files = sorted(glob.glob(pattern))
        if not files:
            print(f"No tc_*_item_master.csv files found in {directory}")
            sys.exit(1)
        for f in files:
            prefix = os.path.basename(f).replace("_item_master.csv", "")
            analyze_test_case(directory, prefix)


if __name__ == "__main__":
    main()
