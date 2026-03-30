#!/usr/bin/env python3
"""Lint cross-references in the investigation workspace.

Scans SKILL.md, agents/README.md, agents/pipeline.yaml, and
issue-analyzer/references/*.md for file paths that no longer exist.

Usage:
    python3 scripts/lint_refs.py          # from workspace root
    python3 scripts/lint_refs.py --fix    # future: auto-fix placeholder
"""

import os
import re
import sys
from pathlib import Path
from typing import Optional

# ── Config ──────────────────────────────────────────────────────────
WORKSPACE = Path(__file__).resolve().parent.parent  # one level up from scripts/

# Files to scan for references
SCAN_GLOBS = [
    "*/SKILL.md",
    "agents/README.md",
    "agents/pipeline.yaml",
    "issue-analyzer/references/*.md",
    "investigations/new_investigation.sh",
]

# Patterns that extract file paths from markdown / yaml
PATH_PATTERNS = [
    # Markdown links: [text](path/to/file)
    re.compile(r'\[.*?\]\((?!http|mailto|#)([^)]+)\)'),
    # Backtick-quoted paths: `some/path.py`  `some/path.md`
    re.compile(r'`((?:[\w.~-]+/)+[\w.-]+\.\w+)`'),
    # Python/shell commands with paths: python3 path/to/script.py
    re.compile(r'(?:python3?|bash|sh)\s+((?:[\w.~/-]+/)+[\w.-]+\.py)'),
    # --out / --file flags: --out investigations/123/01_artifacts
    re.compile(r'--(?:out|file)\s+((?:[\w.~/-]+/)+[\w.-]+)'),
]

# Paths to always ignore (templates with placeholders)
IGNORE_PATTERNS = [
    re.compile(r'<\w+>'),           # contains <placeholder>
    re.compile(r'\$\{?\w+\}?'),     # contains $VAR or ${VAR}
    re.compile(r'^~/'),             # home-relative paths (outside workspace)
    re.compile(r'^copilot-skill:'), # VS Code virtual scheme
    re.compile(r'^#'),              # anchor-only links
    re.compile(r'script_name'),     # documentation placeholder
]

# Known external/virtual paths that are valid but outside workspace
KNOWN_EXTERNAL = {
    "~/.copilot/agents/",
}

# For files in agents/, bare `references/` paths resolve under ado-issue-analyzer/
CONTEXT_ROOTS = {
    "agents": ["ado-issue-analyzer"],
}


def should_ignore(path_str: str) -> bool:
    """Return True if this path should be skipped."""
    for pat in IGNORE_PATTERNS:
        if pat.search(path_str):
            return True
    return False


def resolve_path(ref_path: str, source_file: Path) -> Optional[Path]:
    """Try to resolve a reference path relative to workspace or source file."""
    # Strip markdown anchors and query params
    clean = ref_path.split('#')[0].split('?')[0].strip()
    if not clean:
        return None

    # Try relative to workspace root first
    candidate = WORKSPACE / clean
    if candidate.exists():
        return candidate

    # Try relative to the source file's directory
    candidate = source_file.parent / clean
    if candidate.exists():
        return candidate

    # Try context roots (e.g., agents/ files may reference ado-issue-analyzer/references/)
    source_dir = source_file.parent.relative_to(WORKSPACE).parts[0] if source_file.is_relative_to(WORKSPACE) else ""
    for ctx_root in CONTEXT_ROOTS.get(source_dir, []):
        candidate = WORKSPACE / ctx_root / clean
        if candidate.exists():
            return candidate

    return None


def scan_file(filepath: Path) -> list:
    """Scan a single file for broken references."""
    issues = []
    try:
        content = filepath.read_text(encoding="utf-8")
    except Exception as e:
        issues.append({"file": filepath, "line": 0, "ref": str(filepath), "reason": f"Cannot read: {e}"})
        return issues

    for line_num, line in enumerate(content.splitlines(), start=1):
        for pattern in PATH_PATTERNS:
            for match in pattern.finditer(line):
                ref = match.group(1).strip()
                if should_ignore(ref):
                    continue
                resolved = resolve_path(ref, filepath)
                if resolved is None:
                    issues.append({
                        "file": filepath,
                        "line": line_num,
                        "ref": ref,
                        "reason": "File not found",
                    })
    return issues


def collect_files() -> list:
    """Collect all files matching SCAN_GLOBS."""
    files = []
    for glob_pat in SCAN_GLOBS:
        matches = sorted(WORKSPACE.glob(glob_pat))
        files.extend(matches)
    return files


def main():
    files = collect_files()
    if not files:
        print(f"⚠  No files matched scan globs under {WORKSPACE}")
        sys.exit(1)

    all_issues = []
    for f in files:
        all_issues.extend(scan_file(f))

    # Print results
    print(f"\n{'='*60}")
    print(f"  Investigation Reference Lint")
    print(f"  Workspace: {WORKSPACE}")
    print(f"  Files scanned: {len(files)}")
    print(f"{'='*60}\n")

    if not all_issues:
        print("✓  All references valid. No stale paths found.\n")
        sys.exit(0)

    print(f"✗  {len(all_issues)} stale reference(s) found:\n")
    for issue in all_issues:
        rel = issue["file"].relative_to(WORKSPACE)
        print(f"  {rel}:{issue['line']}")
        print(f"    → {issue['ref']}")
        print(f"    {issue['reason']}\n")

    sys.exit(1)


if __name__ == "__main__":
    main()
