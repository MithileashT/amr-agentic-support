#!/usr/bin/env python3
from __future__ import annotations
"""Switch all OKS repos to the versions matching an rr_oks tag.

Usage:
    python set_versions.py <rr_oks_tag> [--oks-ref DIR] [--dry-run]
    python set_versions.py --from-versions-txt <path> [--oks-ref DIR] [--dry-run]

Examples:
    python set_versions.py 2.9.0-rc4
    python set_versions.py --from-versions-txt attachments/93316/versions.txt
    python set_versions.py 2.9.0-rc4 --dry-run

Reads versions.env from the rr_oks tag, then checks out the correct
tag/branch in each companion repo and initializes submodules.
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

OKS_REF_DEFAULT = Path(os.environ.get("OKS_REF", "."))

# Maps versions.env keys to repo directories and tag prefixes.
# prefix: prepended to the tag value when checking out (e.g., OWM uses "v" prefix)
REPO_MAP = {
    "OWM_TAG":        {"dir": "rapyuta-owm",                "prefix": "v"},
    "WMS_SERVER_TAG": {"dir": "rapyuta-wms",                "prefix": "v"},
    "HANDY_TAG":      {"dir": "rr_oks_business_application", "prefix": ""},
    "SYSTEM_UI_TAG":  {"dir": "rr_system_ui",                "prefix": ""},
}

# All repos that should receive a .env file with the full versions
ALL_REPOS = ["rr_oks", "rapyuta-owm", "rapyuta-wms", "rr_oks_business_application", "rr_system_ui"]


def run(cmd: list[str], cwd: Path, dry_run: bool = False) -> subprocess.CompletedProcess:
    cmd_str = " ".join(cmd)
    if dry_run:
        print(f"  [dry-run] {cmd_str}  (in {cwd})")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  WARN: `{cmd_str}` failed in {cwd}:\n    {result.stderr.strip()}", file=sys.stderr)
    return result


def parse_versions_env(content: str) -> dict[str, str]:
    versions = {}
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            key, val = line.split("=", 1)
            versions[key.strip()] = val.strip()
    return versions


def get_versions_env_at_tag(rr_oks_dir: Path, tag: str) -> dict[str, str]:
    result = subprocess.run(
        ["git", "show", f"{tag}:versions.env"],
        cwd=rr_oks_dir, capture_output=True, text=True,
    )
    if result.returncode != 0:
        print(f"Error: Could not read versions.env at tag '{tag}' in {rr_oks_dir}", file=sys.stderr)
        print(f"  {result.stderr.strip()}", file=sys.stderr)
        sys.exit(1)
    return parse_versions_env(result.stdout)


def extract_rr_oks_version(versions_txt: Path) -> str:
    content = versions_txt.read_text()
    match = re.search(r'rr_oks Version:\s*(\S+)', content)
    if not match:
        print(f"Error: Could not find 'rr_oks Version:' in {versions_txt}", file=sys.stderr)
        sys.exit(1)
    return match.group(1)


def fetch_repo(repo_dir: Path, dry_run: bool):
    if not (repo_dir / ".git").exists():
        print(f"  Skipping fetch (not a git repo): {repo_dir}")
        return
    print(f"  Fetching {repo_dir.name}...")
    run(["git", "fetch", "--tags", "--prune"], cwd=repo_dir, dry_run=dry_run)


def checkout_tag(repo_dir: Path, tag: str, dry_run: bool) -> bool:
    if not (repo_dir / ".git").exists():
        print(f"  SKIP: {repo_dir.name} is not a git repo")
        return False

    # Check if tag exists
    result = subprocess.run(
        ["git", "rev-parse", "--verify", f"refs/tags/{tag}"],
        cwd=repo_dir, capture_output=True, text=True,
    )
    if result.returncode != 0:
        # Try without prefix / with alternate prefix
        print(f"  WARN: Tag '{tag}' not found in {repo_dir.name}, trying as branch...")
        result = subprocess.run(
            ["git", "rev-parse", "--verify", f"origin/{tag}"],
            cwd=repo_dir, capture_output=True, text=True,
        )
        if result.returncode != 0:
            print(f"  ERROR: Neither tag '{tag}' nor branch 'origin/{tag}' found in {repo_dir.name}")
            return False
        run(["git", "checkout", f"origin/{tag}", "--detach"], cwd=repo_dir, dry_run=dry_run)
        return True

    run(["git", "checkout", f"tags/{tag}", "--detach"], cwd=repo_dir, dry_run=dry_run)
    return True


def checkout_rr_oks(rr_oks_dir: Path, tag: str, dry_run: bool) -> bool:
    print(f"\n[rr_oks] Checking out tag: {tag}")
    fetch_repo(rr_oks_dir, dry_run)
    ok = checkout_tag(rr_oks_dir, tag, dry_run)
    if ok:
        print(f"  Initializing submodules...")
        run(["git", "submodule", "update", "--init", "--recursive"], cwd=rr_oks_dir, dry_run=dry_run)
    return ok


def checkout_companion_repos(oks_ref: Path, versions: dict[str, str], dry_run: bool):
    for env_key, config in REPO_MAP.items():
        version = versions.get(env_key)
        if not version:
            print(f"\n[{config['dir']}] SKIP: {env_key} not found in versions.env")
            continue

        repo_dir = oks_ref / config["dir"]
        tag = f"{config['prefix']}{version}"

        print(f"\n[{config['dir']}] Checking out: {tag}  (from {env_key}={version})")
        fetch_repo(repo_dir, dry_run)
        checkout_tag(repo_dir, tag, dry_run)


def write_env_files(oks_ref: Path, tag: str, versions: dict[str, str], dry_run: bool):
    """Write .env files into each repo so docker-compose picks up the right image tags."""
    env_content = f"# Auto-generated by set_versions.py for rr_oks {tag}\n"
    env_content += f"BRANCH_TAG={versions.get('BRANCH_TAG', tag)}\n"
    for key, val in versions.items():
        if key != "BRANCH_TAG":
            env_content += f"{key}={val}\n"

    for repo_name in ALL_REPOS:
        repo_dir = oks_ref / repo_name
        if not repo_dir.exists():
            continue
        env_path = repo_dir / ".env"
        if dry_run:
            print(f"  [dry-run] Write .env to {env_path}")
        else:
            env_path.write_text(env_content)
            print(f"  Wrote .env -> {env_path}")


def print_summary(oks_ref: Path, tag: str, versions: dict[str, str]):
    print("\n" + "=" * 60)
    print(f"VERSION SUMMARY for rr_oks {tag}")
    print("=" * 60)
    print(f"  {'Component':<30} {'Version':<20} {'Repo'}")
    print(f"  {'-'*30} {'-'*20} {'-'*25}")
    print(f"  {'rr_oks':<30} {tag:<20} rr_oks")
    for env_key, config in REPO_MAP.items():
        version = versions.get(env_key, "N/A")
        full_tag = f"{config['prefix']}{version}" if version != "N/A" else "N/A"
        print(f"  {env_key:<30} {full_tag:<20} {config['dir']}")

    # Print other interesting versions from versions.env
    other_keys = [k for k in versions if k not in REPO_MAP and k != "BRANCH_TAG"]
    if other_keys:
        print(f"\n  Other versions (docker/infra):")
        for k in other_keys:
            print(f"    {k:<30} {versions[k]}")
    print("=" * 60)


def verify_repos(oks_ref: Path):
    print("Verifying repo state...")
    repos = ["rr_oks"] + [c["dir"] for c in REPO_MAP.values()]
    for repo_name in repos:
        repo_dir = oks_ref / repo_name
        if not repo_dir.exists():
            print(f"  MISSING: {repo_dir}")
            continue
        result = subprocess.run(
            ["git", "log", "--oneline", "-1"],
            cwd=repo_dir, capture_output=True, text=True,
        )
        head = result.stdout.strip() if result.returncode == 0 else "NOT A GIT REPO"
        result2 = subprocess.run(
            ["git", "describe", "--tags", "--exact-match"],
            cwd=repo_dir, capture_output=True, text=True,
        )
        tag_info = result2.stdout.strip() if result2.returncode == 0 else "(no exact tag)"
        print(f"  {repo_name:<35} {tag_info:<25} {head}")


def main():
    parser = argparse.ArgumentParser(description="Switch OKS repos to matching versions")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("tag", nargs="?", help="rr_oks tag (e.g., 2.9.0-rc4)")
    group.add_argument("--from-versions-txt", type=Path, help="Parse rr_oks version from a versions.txt attachment")
    parser.add_argument("--oks-ref", type=Path, default=OKS_REF_DEFAULT, help=f"Path to oks_ref directory (default: {OKS_REF_DEFAULT})")
    parser.add_argument("--dry-run", action="store_true", help="Print commands without executing")
    parser.add_argument("--verify-only", action="store_true", help="Only show current repo state, don't switch")
    args = parser.parse_args()

    oks_ref = args.oks_ref
    rr_oks_dir = oks_ref / "rr_oks"

    if args.verify_only:
        verify_repos(oks_ref)
        return

    if not args.tag and not args.from_versions_txt:
        parser.error("one of the arguments tag --from-versions-txt is required")

    # Resolve the rr_oks tag
    if args.from_versions_txt:
        tag = extract_rr_oks_version(args.from_versions_txt)
        print(f"Parsed rr_oks version from {args.from_versions_txt}: {tag}")
    else:
        tag = args.tag

    # Read versions.env at that tag
    print(f"Reading versions.env at rr_oks tag '{tag}'...")
    versions = get_versions_env_at_tag(rr_oks_dir, tag)

    print_summary(oks_ref, tag, versions)

    if args.dry_run:
        print("\n[DRY RUN MODE]")

    # Checkout rr_oks first (it's the anchor)
    checkout_rr_oks(rr_oks_dir, tag, args.dry_run)

    # Checkout companion repos
    checkout_companion_repos(oks_ref, versions, args.dry_run)

    # Write .env files into each repo
    print("\n[env] Writing .env files with version tags...")
    write_env_files(oks_ref, tag, versions, args.dry_run)

    # Verify final state
    print("\n--- Final State ---")
    verify_repos(oks_ref)


if __name__ == "__main__":
    main()
