#!/usr/bin/env python3
from __future__ import annotations
"""Preflight check for ADO Issue Analyzer.

Usage:
    python preflight.py [--work-item-id ID] [--oks-ref DIR]

Checks all prerequisites and reports what's ready vs missing.
Exit code 0 = all critical checks pass, non-zero = something missing.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).parent.parent
REFERENCES_DIR = Path(__file__).parent

# Required scripts
SCRIPTS = [
    "ado_download.py",
    "rapyuta_download.py",
    "set_versions.py",
    "load_db.py",
    "clone_repos.py",
]

# Reference docs
REFERENCE_DOCS = [
    "squad_registry.md",
    "db_guide.md",
    "rosbag_guide.md",
]

# OKS repos expected at oks_ref path
OKS_REPOS = [
    "rr_oks",
    "rapyuta-wms",
    "rapyuta-owm",
    "rr_system_ui",
    "rr_oks_business_application",
]

PAT_FILE = Path.home() / ".ado_pat"
RIO_CONFIG = Path.home() / ".config" / "rio-cli" / "config.json"
RAPYUTA_TOKEN = Path.home() / ".rapyuta_token"

# MCP/plugin integrations that need setup + restart
# Each integration has:
#   check_paths: dirs/files whose existence means "installed"
#   check_json: list of (json_file, json_path_parts) — installed if key path exists in JSON
#   install_cmd: how to install
#   needs_restart: whether AI tool must restart after install
INTEGRATIONS = {
    "ado-mcp": {
        "check_paths": [],
        "check_json": [
            # Claude Code
            (Path.home() / ".claude.json", ["mcpServers", "microsoft/azure-devops-mcp"]),
            # VS Code / Copilot
            (Path.home() / ".vscode" / "settings.json", ["mcp", "servers", "azure-devops"]),
            # VS Code workspace (cwd)
            (Path(".vscode") / "mcp.json", ["servers", "azure-devops"]),
        ],
        "install_cmd": "See https://github.com/microsoft/azure-devops-mcp — add to your AI tool's MCP config",
        "needs_restart": True,
        "description": "Azure DevOps MCP — reads/writes ADO work items, comments, queries",
    },
    "slack": {
        "check_paths": [
            # Claude Code plugin cache
            Path.home() / ".claude" / "plugins" / "cache" / "claude-plugins-official" / "slack",
        ],
        "check_json": [
            # Claude Code global config
            (Path.home() / ".claude.json", ["mcpServers", "slack"]),
            # VS Code / Copilot
            (Path.home() / ".vscode" / "settings.json", ["mcp", "servers", "slack"]),
            # VS Code workspace (cwd)
            (Path(".vscode") / "mcp.json", ["servers", "slack"]),
        ],
        "install_cmd": "Add Slack MCP to your AI tool's config (Claude Code: `claude plugins install slack`)",
        "needs_restart": True,
        "description": "Slack MCP — reads threads linked in ADO tickets",
    },
    "grafana": {
        "check_paths": [],
        "check_json": [
            # Claude Code global config
            (Path.home() / ".claude.json", ["mcpServers", "grafana"]),
            # VS Code / Copilot
            (Path.home() / ".vscode" / "settings.json", ["mcp", "servers", "grafana"]),
            # VS Code workspace (cwd)
            (Path(".vscode") / "mcp.json", ["servers", "grafana"]),
        ],
        "check_env": ["GRAFANA_URL", "GRAFANA_SERVICE_ACCOUNT_TOKEN"],
        "install_cmd": "Add mcp-grafana to your AI tool's config: `uvx mcp-grafana` with GRAFANA_URL + GRAFANA_SERVICE_ACCOUNT_TOKEN env vars. See https://github.com/grafana/mcp-grafana",
        "needs_restart": True,
        "description": "Grafana MCP — queries dashboards, logs (Loki), metrics (Prometheus) from ticket Grafana links",
    },
}


def check_mark(ok: bool) -> str:
    return "OK" if ok else "MISSING"


def check_json_path(json_file: Path, key_path: list[str]) -> bool:
    """Check if a nested key path exists in a JSON file."""
    if not json_file.exists():
        return False
    try:
        data = json.loads(json_file.read_text())
        for key in key_path:
            if not isinstance(data, dict) or key not in data:
                return False
            data = data[key]
        return True
    except (json.JSONDecodeError, KeyError):
        return False


def check_ado_pat() -> tuple[bool, str]:
    if os.environ.get("ADO_PAT", "").strip():
        return True, "ADO_PAT env var set"
    if PAT_FILE.exists() and PAT_FILE.read_text().strip():
        return True, f"Found at {PAT_FILE}"
    return False, f"Set ADO_PAT env var or save PAT to {PAT_FILE}"


def check_rapyuta_token() -> tuple[bool, str]:
    if os.environ.get("RAPYUTA_TOKEN", "").strip():
        return True, "RAPYUTA_TOKEN env var set"
    if RIO_CONFIG.exists():
        try:
            config = json.loads(RIO_CONFIG.read_text())
            if config.get("auth_token", "").strip():
                return True, f"Found in {RIO_CONFIG} (rio CLI)"
        except (json.JSONDecodeError, KeyError):
            pass
    if RAPYUTA_TOKEN.exists() and RAPYUTA_TOKEN.read_text().strip():
        return True, f"Found at {RAPYUTA_TOKEN}"
    return False, "Run `rio auth login` or save token to ~/.rapyuta_token"


def check_tool(name: str) -> tuple[bool, str]:
    path = shutil.which(name)
    if path:
        return True, path
    return False, f"`{name}` not found in PATH"


def check_python_package(name: str) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            [sys.executable, "-c", f"import {name}; print({name}.__version__ if hasattr({name}, '__version__') else 'installed')"],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            return True, result.stdout.strip()
        return False, f"`pip install {name}`"
    except Exception:
        return False, f"`pip install {name}`"


def check_docker_running() -> tuple[bool, str]:
    try:
        result = subprocess.run(["docker", "info"], capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            return True, "Docker daemon running"
        return False, "Docker installed but daemon not running"
    except FileNotFoundError:
        return False, "Docker not installed"
    except Exception as e:
        return False, str(e)


def check_scripts() -> list[tuple[str, bool, str]]:
    results = []
    for script in SCRIPTS:
        path = REFERENCES_DIR / script
        ok = path.exists()
        results.append((script, ok, str(path) if ok else f"Expected at {path}"))
    return results


def check_reference_docs() -> list[tuple[str, bool, str]]:
    results = []
    for doc in REFERENCE_DOCS:
        path = REFERENCES_DIR / doc
        ok = path.exists()
        results.append((doc, ok, str(path) if ok else f"Expected at {path}"))
    return results


def check_oks_repos(oks_ref: Path | None) -> list[tuple[str, bool, str]]:
    if not oks_ref:
        return [("oks_ref", False, "Not specified (use --oks-ref or set during analysis)")]
    if not oks_ref.exists():
        return [("oks_ref", False, f"Path does not exist: {oks_ref}")]

    results = []
    for repo in OKS_REPOS:
        repo_dir = oks_ref / repo
        ok = (repo_dir / ".git").exists()
        results.append((repo, ok, str(repo_dir) if ok else f"Not found at {repo_dir}"))
    return results


def main():
    parser = argparse.ArgumentParser(description="ADO Issue Analyzer preflight check")
    parser.add_argument("--work-item-id", type=int, help="Work item ID (for context)")
    parser.add_argument("--oks-ref", type=Path, help="Path to OKS repos checkout")
    args = parser.parse_args()

    all_ok = True

    print("=" * 60)
    print("ADO Issue Analyzer — Preflight Check")
    print("=" * 60)

    # Auth
    print("\n## Authentication")
    for name, checker in [("ADO PAT", check_ado_pat), ("Rapyuta token", check_rapyuta_token)]:
        ok, detail = checker()
        print(f"  [{check_mark(ok)}] {name}: {detail}")
        if not ok:
            all_ok = False

    # Tools
    print("\n## Tools")
    for name in ["docker", "rio", "git"]:
        ok, detail = check_tool(name)
        print(f"  [{check_mark(ok)}] {name}: {detail}")
        if name == "docker" and ok:
            dok, ddetail = check_docker_running()
            print(f"  [{check_mark(dok)}] docker daemon: {ddetail}")
            if not dok:
                all_ok = False
        if name in ("docker", "git") and not ok:
            all_ok = False

    # Python packages
    print("\n## Python packages")
    for pkg in ["rosbags"]:
        ok, detail = check_python_package(pkg)
        print(f"  [{check_mark(ok)}] {pkg}: {detail}")

    # Scripts
    print("\n## Scripts")
    for name, ok, detail in check_scripts():
        print(f"  [{check_mark(ok)}] {name}: {detail}")
        if not ok:
            all_ok = False

    # Reference docs
    print("\n## Reference docs")
    for name, ok, detail in check_reference_docs():
        print(f"  [{check_mark(ok)}] {name}: {detail}")

    # Integrations (MCP servers, plugins)
    print("\n## Integrations (optional but recommended)")
    setup_needed = []
    for name, config in INTEGRATIONS.items():
        installed = any(p.exists() for p in config.get("check_paths", []))
        if not installed:
            installed = any(
                check_json_path(jf, kp)
                for jf, kp in config.get("check_json", [])
            )
        # Also check for required env vars (e.g., Grafana token)
        missing_env = [v for v in config.get("check_env", []) if not os.environ.get(v, "").strip()]
        if installed:
            print(f"  [OK] {name}: {config['description']}")
            if missing_env:
                print(f"       WARNING: MCP configured but env vars missing: {', '.join(missing_env)}")
            if config.get("needs_restart"):
                print(f"       NOTE: If just installed, RESTART your AI tool for OAuth/activation.")
        else:
            print(f"  [MISSING] {name}: {config['description']}")
            print(f"       Install: {config['install_cmd']}")
            if config.get("needs_restart"):
                print(f"       After install: RESTART your AI tool to complete OAuth setup.")
            setup_needed.append(name)

    # OKS repos (optional — only needed for full mode)
    print("\n## OKS repos (full mode only)")
    for name, ok, detail in check_oks_repos(args.oks_ref):
        print(f"  [{check_mark(ok)}] {name}: {detail}")

    if setup_needed:
        print(f"\n## Action required")
        for name in setup_needed:
            cfg = INTEGRATIONS[name]
            print(f"  {name}: Run `{cfg['install_cmd']}` then RESTART your AI tool.")

    print("\n" + "=" * 60)
    if all_ok:
        print("All critical checks passed. Ready to analyze.")
    else:
        print("Some checks failed. Fix the MISSING items above.")
    print("=" * 60)

    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
