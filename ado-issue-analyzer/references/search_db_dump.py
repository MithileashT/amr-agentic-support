#!/usr/bin/env python3
"""Search and extract data from PostgreSQL cluster dump files.

Stream-parses large .sql dump files without loading into memory.

Usage:
    python search_db_dump.py <dump.sql> --list-tables
    python search_db_dump.py <dump.sql> --table <name> --schema
    python search_db_dump.py <dump.sql> --table <name> [--grep <pattern>] [--limit N]
    python search_db_dump.py <dump.sql> --table <name> --schema --database <db>

Examples:
    python search_db_dump.py dump.sql --list-tables
    python search_db_dump.py dump.sql --table works_workbase --schema --database gwm_core
    python search_db_dump.py dump.sql --table works_workbase --grep "Completed" --limit 20
    python search_db_dump.py dump.sql --table asn --grep "" --database rapyuta_wms --limit 50
"""

from __future__ import annotations

import argparse
import re
import sys


def iter_lines(path: str):
    """Yield lines from a file, handling large files efficiently."""
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            yield line


def detect_database(line: str) -> str | None:
    """Detect \\connect <database> directives."""
    line = line.strip()
    if line.startswith("\\connect "):
        parts = line.split()
        if len(parts) >= 2:
            return parts[1]
    return None


def list_tables(path: str) -> dict[str, list[str]]:
    """List all tables grouped by database."""
    current_db = "(unknown)"
    tables: dict[str, list[str]] = {}

    for line in iter_lines(path):
        db = detect_database(line)
        if db:
            current_db = db
            continue

        m = re.match(r"CREATE TABLE (\S+)", line)
        if m:
            table_name = m.group(1)
            tables.setdefault(current_db, []).append(table_name)

    return tables


def get_table_schema(path: str, table_name: str, database: str | None = None) -> list[str]:
    """Extract CREATE TABLE definition for a given table."""
    current_db = "(unknown)"
    capturing = False
    schema_lines: list[str] = []
    found = False

    for line in iter_lines(path):
        db = detect_database(line)
        if db:
            current_db = db
            continue

        if database and current_db != database:
            continue

        if not capturing:
            # Match CREATE TABLE with the table name (with or without schema prefix)
            if re.match(rf"CREATE TABLE (\S+\.)?{re.escape(table_name)}\s", line):
                capturing = True
                schema_lines = [line.rstrip()]
                continue
        else:
            schema_lines.append(line.rstrip())
            if line.strip() == ");":
                found = True
                break

    return schema_lines if found else []


def get_copy_data(path: str, table_name: str, database: str | None = None,
                  grep_pattern: str | None = None, limit: int = 0) -> tuple[str, list[str]]:
    """Extract COPY data rows for a given table.

    Returns (header_line, matching_rows).
    """
    current_db = "(unknown)"
    capturing = False
    header = ""
    rows: list[str] = []
    count = 0

    for line in iter_lines(path):
        db = detect_database(line)
        if db:
            current_db = db
            continue

        if database and current_db != database:
            if capturing:
                # Crossed into a different database while capturing — shouldn't happen
                # but be safe
                break
            continue

        if not capturing:
            # Match COPY with the table name
            m = re.match(rf"COPY (\S+\.)?{re.escape(table_name)}\s", line)
            if m:
                capturing = True
                header = line.rstrip()
                continue
        else:
            if line.startswith("\\."):
                break
            if grep_pattern is not None:
                if grep_pattern == "" or re.search(grep_pattern, line, re.IGNORECASE):
                    rows.append(line.rstrip())
                    count += 1
            else:
                rows.append(line.rstrip())
                count += 1

            if limit and count >= limit:
                break

    return header, rows


def print_tables(tables: dict[str, list[str]]):
    """Pretty-print table listing."""
    for db in sorted(tables.keys()):
        print(f"\n=== Database: {db} ({len(tables[db])} tables) ===")
        for t in sorted(tables[db]):
            print(f"  {t}")
    total = sum(len(v) for v in tables.values())
    print(f"\nTotal: {total} tables across {len(tables)} databases")


def main():
    parser = argparse.ArgumentParser(
        description="Search and extract data from PostgreSQL cluster dump files"
    )
    parser.add_argument("dump_file", help="Path to the .sql dump file")
    parser.add_argument("--list-tables", action="store_true", help="List all tables grouped by database")
    parser.add_argument("--table", help="Table name to inspect (without schema prefix)")
    parser.add_argument("--schema", action="store_true", help="Show CREATE TABLE definition")
    parser.add_argument("--grep", help="Filter COPY data rows matching this regex pattern (empty string = all rows)")
    parser.add_argument("--limit", type=int, default=0, help="Max rows to return (0 = unlimited)")
    parser.add_argument("--database", help="Scope to a specific database section")
    args = parser.parse_args()

    if args.list_tables:
        tables = list_tables(args.dump_file)
        print_tables(tables)
        return

    if not args.table:
        parser.error("--table is required unless --list-tables is used")

    if args.schema:
        schema = get_table_schema(args.dump_file, args.table, database=args.database)
        if schema:
            print("\n".join(schema))
        else:
            db_msg = f" in database '{args.database}'" if args.database else ""
            print(f"Table '{args.table}' not found{db_msg}.", file=sys.stderr)
            sys.exit(1)
        # If only --schema was requested, stop here
        if args.grep is None and not args.limit:
            return

    # Extract COPY data
    grep = args.grep if args.grep is not None else None

    # Default: if neither --schema nor --grep nor --limit, show all data
    if not args.schema and grep is None:
        grep = ""  # match all

    if grep is not None:
        header, rows = get_copy_data(
            args.dump_file, args.table,
            database=args.database,
            grep_pattern=grep,
            limit=args.limit or 0,
        )
        if header:
            # Parse column names from COPY header
            col_match = re.match(r"COPY \S+ \((.+)\) FROM stdin;", header)
            if col_match:
                columns = [c.strip() for c in col_match.group(1).split(",")]
                print(f"\nColumns ({len(columns)}): {', '.join(columns)}")
            print(f"Rows matched: {len(rows)}")
            if args.limit:
                print(f"(limited to {args.limit})")
            print()
            for row in rows:
                print(row)
        else:
            db_msg = f" in database '{args.database}'" if args.database else ""
            print(f"No COPY data found for table '{args.table}'{db_msg}.", file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    main()
