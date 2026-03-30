#!/usr/bin/env python3
"""Save raw MCP tool output to attachments/<id>/ for manual review.

Usage:
    echo '<json>' | python3 references/save_evidence.py --id 97621 --name loki_gwm
"""
import argparse, json, sys
from datetime import datetime, timezone
from pathlib import Path

def save(ticket_id: str, name: str, data, base: str = "attachments") -> Path:
    out_dir = Path(base) / str(ticket_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%H%M%S")
    out_file = out_dir / f"{name}_{ts}.json"
    if isinstance(data, str):
        out_file.write_text(data)
    else:
        out_file.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    print(f"Saved: {out_file}", file=sys.stderr)
    return out_file

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", required=True, help="Ticket ID e.g. 97621")
    parser.add_argument("--name", required=True, help="Evidence name e.g. loki_gwm")
    parser.add_argument("--base", default="attachments")
    args = parser.parse_args()
    data = sys.stdin.read()
    save(args.id, args.name, data, args.base)

if __name__ == "__main__":
    main()
