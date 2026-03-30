#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Look up site config from rr_oks_deploy.

Usage:
    python config_lookup.py <site_name> [--deploy-repo DIR] [--component COMP] [--show-features] [--show-devices] [--show-versions] [--show-all]

Finds the site folder (fuzzy match across prod/stag/sim), reads values.source.yaml,
and prints the requested config sections.

Examples:
    python config_lookup.py minamino --show-versions
    python config_lookup.py hirano-2f --component server --show-features
    python config_lookup.py nippan --show-all
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    # Fallback: try to parse values.source.yaml with basic regex if PyYAML not available
    yaml = None


def find_site_folder(deploy_repo: Path, site_query: str) -> Path | None:
    """Fuzzy-match a site name across prod/stag/sim folders."""
    query = site_query.lower().replace(" ", "-").replace("_", "-")
    candidates: list[tuple[int, Path]] = []

    for env in ("prod", "stag", "sim"):
        env_dir = deploy_repo / "sites" / env
        if not env_dir.is_dir():
            continue
        for site_dir in sorted(env_dir.iterdir()):
            if not site_dir.is_dir():
                continue
            name = site_dir.name.lower()
            # Exact match
            if name == query:
                return site_dir
            # Substring match (score by position — earlier = better)
            if query in name:
                candidates.append((name.index(query), site_dir))
            elif name in query:
                candidates.append((50, site_dir))

    if candidates:
        candidates.sort(key=lambda x: x[0])
        return candidates[0][1]
    return None


def load_values(site_dir: Path) -> dict:
    """Load values.source.yaml (preferred) or values.yaml from a site folder."""
    for fname in ("values.source.yaml", "values.yaml"):
        path = site_dir / fname
        if path.exists():
            if yaml is None:
                print(f"[WARNING] PyYAML not installed. Raw file: {path}", file=sys.stderr)
                print(path.read_text())
                sys.exit(0)
            with open(path) as f:
                return yaml.safe_load(f) or {}
    return {}


def get_nested(data: dict, *keys, default=None):
    """Safely get nested dict value."""
    for k in keys:
        if not isinstance(data, dict):
            return default
        data = data.get(k, default)
    return data


def print_section(title: str, data):
    """Print a section header + YAML dump."""
    print(f"\n## {title}")
    if yaml:
        print(yaml.dump(data, default_flow_style=False, sort_keys=False).rstrip())
    else:
        print(data)


def show_versions(values: dict):
    """Print deployment version and image tag overrides."""
    print_section("Versions", {
        "deployment_version": values.get("deployment_version", "?"),
        "image_tags": values.get("image_tags", {}),
    })


def show_features(values: dict, component: str | None = None):
    """Print feature flags, optionally filtered by component."""
    feature_keys = ["server", "robot", "station", "elevator", "guardian", "wms", "datastores"]
    if component:
        # Match component to its feature section
        comp_map = {
            "server": "server", "oks_server": "server",
            "robot": "robot", "oks_bot": "robot",
            "station": "station",
            "elevator": "elevator",
            "guardian": "guardian", "oks_guardian": "guardian",
            "wms": "wms",
            "datastores": "datastores", "postgres": "datastores", "redis": "datastores",
        }
        key = comp_map.get(component.lower())
        if key and key in values:
            print_section(f"Features ({key})", values[key])
        else:
            print(f"\n[No feature section found for component '{component}']")
            # Show common flags that might be relevant
            common = values.get("common", {})
            relevant = {k: v for k, v in common.items()
                        if any(x in k.lower() for x in ["enable", "use_", "mount_", "simulation"])}
            if relevant:
                print_section("Common feature flags", relevant)
    else:
        for key in feature_keys:
            if key in values:
                print_section(f"Features ({key})", values[key])
        # Also show common feature-like flags
        common = values.get("common", {})
        relevant = {k: v for k, v in common.items()
                    if any(x in k.lower() for x in ["enable", "use_", "mount_", "simulation"])}
        if relevant:
            print_section("Common feature flags", relevant)


def show_devices(values: dict):
    """Print device/hardware inventory."""
    device = values.get("device", {})
    if device:
        print_section("Devices", device)
    common = values.get("common", {})
    info = {}
    for k in ("no_robots", "site", "map", "ros_domain_id"):
        if k in common:
            info[k] = common[k]
    if info:
        print_section("Site info", info)


def list_config_files(site_dir: Path):
    """List site-specific config override files."""
    configs_dir = site_dir / "configs"
    if not configs_dir.is_dir():
        print("\n## Config overrides: none")
        return
    print("\n## Config override files (site-specific)")
    for p in sorted(configs_dir.rglob("*")):
        if p.is_file():
            rel = p.relative_to(configs_dir)
            size = p.stat().st_size
            print(f"  {rel}  ({size} bytes)")


def main():
    parser = argparse.ArgumentParser(description="Look up OKS site config")
    parser.add_argument("site", help="Site name (fuzzy match: 'minamino', 'hirano-2f', etc.)")
    parser.add_argument("--deploy-repo", type=Path,
                        default=Path(os.environ.get("OKS_REF", ".")) / "rr_oks_deploy",
                        help="Path to rr_oks_deploy repo (default: $OKS_REF/rr_oks_deploy)")
    parser.add_argument("--component", help="Filter features by component (server, robot, station, etc.)")
    parser.add_argument("--show-versions", action="store_true", help="Show deployment version + image tags")
    parser.add_argument("--show-features", action="store_true", help="Show feature flags")
    parser.add_argument("--show-devices", action="store_true", help="Show device/hardware inventory")
    parser.add_argument("--show-configs", action="store_true", help="List site-specific config override files")
    parser.add_argument("--show-all", action="store_true", help="Show everything")
    args = parser.parse_args()

    if not args.deploy_repo.is_dir():
        print(f"Error: rr_oks_deploy not found at {args.deploy_repo}", file=sys.stderr)
        print("Set OKS_REF env var or use --deploy-repo", file=sys.stderr)
        sys.exit(1)

    site_dir = find_site_folder(args.deploy_repo, args.site)
    if not site_dir:
        print(f"Error: No site matching '{args.site}' in {args.deploy_repo / 'sites'}", file=sys.stderr)
        # List available sites
        for env in ("prod", "stag", "sim"):
            env_dir = args.deploy_repo / "sites" / env
            if env_dir.is_dir():
                sites = [d.name for d in sorted(env_dir.iterdir()) if d.is_dir()]
                if sites:
                    print(f"  {env}: {', '.join(sites)}", file=sys.stderr)
        sys.exit(1)

    print(f"Site: {site_dir.relative_to(args.deploy_repo)}")

    values = load_values(site_dir)
    if not values:
        print("Warning: No values.source.yaml or values.yaml found", file=sys.stderr)

    show_any = args.show_versions or args.show_features or args.show_devices or args.show_configs or args.show_all

    if not show_any:
        # Default: show versions + features
        args.show_versions = True
        args.show_features = True

    if args.show_all or args.show_versions:
        show_versions(values)
    if args.show_all or args.show_features:
        show_features(values, args.component)
    if args.show_all or args.show_devices:
        show_devices(values)
    if args.show_all or args.show_configs:
        list_config_files(site_dir)


if __name__ == "__main__":
    main()
