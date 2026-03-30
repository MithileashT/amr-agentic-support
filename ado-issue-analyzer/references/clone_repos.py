#!/usr/bin/env python3
"""Clone repos for OKS or Sootballs/AMR into a target directory.

Usage:
  python clone_repos.py ~/oks_repos                        # OKS (default)
  python clone_repos.py ~/sootballs_repos --product sootballs

Clones via SSH. Skips repos that already exist.
"""

import argparse
import subprocess
import sys
from pathlib import Path

REPOS_OKS = {
    "rr_oks": "git@github.com:rapyuta-robotics/rr_oks.git",
    "rapyuta-wms": "git@github.com:rapyuta-robotics/rapyuta-wms.git",
    "rapyuta-owm": "git@github.com:rapyuta-robotics/rapyuta-owm.git",
    "rr_system_ui": "git@github.com:rapyuta-robotics/rr_system_ui.git",
    "rr_oks_business_application": "git@github.com:rapyuta-robotics/rr_oks_business_application.git",
}

REPOS_SOOTBALLS = {
    "rr_sootballs": "git@github.com:rapyuta-robotics/rr_sootballs.git",
    "rr_io_amr": "git@github.com:rapyuta-robotics/rr_io_amr.git",
    "rr_amr_gwm": "git@github.com:rapyuta-robotics/rr_amr_gwm.git",
    "sootballs_ims": "git@github.com:rapyuta-robotics/sootballs_ims.git",
    "sootballs_tasks": "git@github.com:rapyuta-robotics/sootballs_tasks.git",
    "sootballs_wms_interface": "git@github.com:rapyuta-robotics/sootballs_wms_interface.git",
    "sootballs_sites": "git@github.com:rapyuta-robotics/sootballs_sites.git",
    "rr_system_ui": "git@github.com:rapyuta-robotics/rr_system_ui.git",
}


def clone_repo(name: str, url: str, target: Path) -> bool:
    dest = target / name
    if dest.exists():
        print(f"  SKIP: {name} (already exists at {dest})")
        return True

    print(f"  Cloning {name}...")
    result = subprocess.run(
        ["git", "clone", "--recurse-submodules", url, str(dest)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        print(f"  FAILED: {name}\n  {result.stderr.strip()}", file=sys.stderr)
        return False

    print(f"  OK: {name} -> {dest}")
    return True


def main():
    parser = argparse.ArgumentParser(description="Clone product repos for deep mode analysis")
    parser.add_argument("target", type=Path, help="Target directory to clone repos into")
    parser.add_argument(
        "--product",
        choices=["oks", "sootballs"],
        default="oks",
        help="Which product repos to clone (default: oks)",
    )
    args = parser.parse_args()

    target = args.target.resolve()
    target.mkdir(parents=True, exist_ok=True)

    repos = REPOS_OKS if args.product == "oks" else REPOS_SOOTBALLS

    print(f"Cloning {args.product.upper()} repos into {target}...\n")

    ok = 0
    for name, url in repos.items():
        if clone_repo(name, url, target):
            ok += 1

    print(f"\n{ok}/{len(repos)} repos ready in {target}")

    if args.product == "sootballs":
        print("\nNote: rr_io_amr includes submodules (rr_navigation, rr_lbc, rr_gbc, etc.)")
        print("They are initialized automatically via --recurse-submodules above.")

    if ok < len(repos):
        print("Some repos failed to clone. Check SSH key configuration.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
