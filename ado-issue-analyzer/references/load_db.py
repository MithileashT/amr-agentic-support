#!/usr/bin/env python3
from __future__ import annotations
"""Spin up a Postgres container and load a SQL dump into it.

Usage:
    python3 load_db.py <dump.sql> [--port PORT] [--name NAME]
    python3 load_db.py --stop [--name NAME]

Starts a disposable Postgres container, loads the dump, and prints
the connection string. Use --stop to tear it down when done.

Default credentials: postgres / postgres
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_NAME = "ado-analyzer-pg"
DEFAULT_PORT = 15432
PG_USER = "postgres"
PG_PASS = "postgres"


def run(cmd: list[str], check: bool = True, capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=check, capture_output=capture, text=True)


def container_running(name: str) -> bool:
    r = run(["docker", "ps", "-q", "-f", f"name={name}"], capture=True, check=False)
    return bool(r.stdout.strip())


def container_exists(name: str) -> bool:
    r = run(["docker", "ps", "-aq", "-f", f"name={name}"], capture=True, check=False)
    return bool(r.stdout.strip())


def stop_container(name: str) -> None:
    if container_exists(name):
        print(f"Stopping and removing container '{name}'...")
        run(["docker", "rm", "-f", name], check=False)
        print("Done.")
    else:
        print(f"No container named '{name}' found.")


def wait_for_pg(name: str, timeout: int = 30) -> None:
    print("Waiting for Postgres to be ready...", end="", flush=True)
    for _ in range(timeout):
        r = run(
            ["docker", "exec", name, "pg_isready", "-U", PG_USER],
            check=False, capture=True,
        )
        if r.returncode == 0:
            print(" ready.")
            return
        time.sleep(1)
        print(".", end="", flush=True)
    print("\nTimeout waiting for Postgres.")
    sys.exit(1)


def start_container(name: str, port: int) -> None:
    if container_running(name):
        print(f"Container '{name}' already running on port {port}.")
        return

    if container_exists(name):
        run(["docker", "rm", "-f", name], check=False)

    print(f"Starting Postgres container '{name}' on port {port}...")
    run([
        "docker", "run", "-d",
        "--name", name,
        "-e", f"POSTGRES_USER={PG_USER}",
        "-e", f"POSTGRES_PASSWORD={PG_PASS}",
        "-e", "POSTGRES_DB=postgres",
        "-p", f"{port}:5432",
        "postgres:16-alpine",
    ])
    wait_for_pg(name)


def load_dump(name: str, dump_path: Path) -> None:
    print(f"Loading dump: {dump_path.name} ({dump_path.stat().st_size / 1024 / 1024:.0f} MB)...")

    # Use psql to load the dump - handles CREATE DATABASE, schemas, etc.
    with open(dump_path) as f:
        r = subprocess.run(
            ["docker", "exec", "-i", name, "psql", "-U", PG_USER, "-f", "-"],
            stdin=f,
            capture_output=True,
            text=True,
        )

    # Count errors vs successes (psql is noisy)
    errors = [l for l in r.stderr.splitlines() if "ERROR" in l]
    if errors:
        print(f"  Loaded with {len(errors)} error(s) (usually harmless role/extension issues).")
        for e in errors[:5]:
            print(f"    {e}")
        if len(errors) > 5:
            print(f"    ... and {len(errors) - 5} more")
    else:
        print("  Loaded successfully.")

    # List databases that were created
    r = run(
        ["docker", "exec", name, "psql", "-U", PG_USER, "-d", "postgres", "-t", "-c",
         "SELECT datname FROM pg_database WHERE datistemplate = false ORDER BY datname;"],
        capture=True, check=False,
    )
    if r.returncode == 0:
        dbs = [d.strip() for d in r.stdout.splitlines() if d.strip()]
        print(f"\n  Available databases: {', '.join(dbs)}")
    else:
        print(f"\n  (Could not list databases: {r.stderr.strip()})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Load SQL dump into a Postgres container")
    parser.add_argument("dump", nargs="?", type=Path, help="Path to .sql dump file")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"Host port (default: {DEFAULT_PORT})")
    parser.add_argument("--name", default=DEFAULT_NAME, help=f"Container name (default: {DEFAULT_NAME})")
    parser.add_argument("--stop", action="store_true", help="Stop and remove the container")
    args = parser.parse_args()

    if args.stop:
        stop_container(args.name)
        return

    if not args.dump:
        parser.print_help()
        sys.exit(1)

    if not args.dump.exists():
        print(f"Error: dump file not found: {args.dump}", file=sys.stderr)
        sys.exit(1)

    start_container(args.name, args.port)
    load_dump(args.name, args.dump)

    print(f"\n  Connection: postgresql://{PG_USER}:{PG_PASS}@localhost:{args.port}/<database>")
    print(f"  psql:       docker exec -it {args.name} psql -U {PG_USER} -d <database>")
    print(f"  Stop:       python3 {__file__} --stop")


if __name__ == "__main__":
    main()
