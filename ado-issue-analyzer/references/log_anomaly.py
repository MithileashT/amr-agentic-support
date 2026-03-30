#!/usr/bin/env python3
from __future__ import annotations
"""ML anomaly detection on log lines from any source.

Works with Loki logs, rosbag /rosout messages, downloaded .log files,
or any other log source — just format as JSON lines on stdin.

Usage:
    cat logs.jsonl | python log_anomaly.py [--window-size 5]

Input (stdin): JSON lines, one log entry per line.
  Each line: {"timestamp": "ISO8601", "message": "log text", "level": "INFO", "deployment": "oks_bot_69"}

  Sources and how to format:
  - Loki (Grafana MCP): query_loki_logs response → JSON lines directly
  - Rosbag /rosout: extract with rosbag reader → format each msg as JSON line
  - Downloaded .log files: parse lines → format as JSON lines
  The only required field is "message". "timestamp" enables time windowing.

Output (stdout): JSON object with anomalous_windows.

Exit codes: 0 = success, 1 = error, 2 = no logs provided.

Optional dependencies:
  - drain3: Log template mining (pip install drain3)
  - scikit-learn: Isolation Forest anomaly detection (pip install scikit-learn)
  If missing, falls back to a simple regex-based template grouper + statistical scoring.
"""

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

# --- Optional ML imports (graceful degradation) ---
try:
    from drain3.template_miner import TemplateMiner
    from drain3.template_miner_config import TemplateMinerConfig
    HAS_DRAIN3 = True
except ImportError:
    HAS_DRAIN3 = False

try:
    import numpy as np
    from sklearn.ensemble import IsolationForest
    HAS_SKLEARN = True
except ImportError:
    HAS_SKLEARN = False


# ---------------------------------------------------------------------------
# Log entry parsing
# ---------------------------------------------------------------------------

def parse_log_entry(line: str) -> dict | None:
    """Parse a single JSON log line into a dict with timestamp_ns and message."""
    line = line.strip()
    if not line:
        return None
    try:
        entry = json.loads(line)
    except json.JSONDecodeError:
        return None

    ts_raw = entry.get("timestamp", "")
    message = entry.get("message", "")

    # Convert ISO8601 timestamp to nanoseconds
    try:
        if isinstance(ts_raw, (int, float)):
            ts_ns = int(ts_raw)
        else:
            dt = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
            ts_ns = int(dt.timestamp() * 1e9)
    except (ValueError, TypeError, OSError):
        return None

    return {
        "timestamp_ns": ts_ns,
        "message": message,
        "level": entry.get("level", "INFO"),
        "deployment": entry.get("deployment", ""),
    }


def extract_log_level(message: str) -> str:
    """Extract log level from message text.

    Handles common formats: [WARN], WARN:, level=warn, WARNING, etc.
    Returns UNKNOWN (not INFO) when no level found, so unparseable logs
    aren't silently filtered from anomaly output.
    """
    m = re.search(
        r"\[?(INFO|WARN(?:ING)?|ERROR|DEBUG|TRACE|CRITICAL|FATAL)\]?",
        message,
        re.IGNORECASE,
    )
    if m:
        level = m.group(1).upper()
        return "WARN" if level == "WARNING" else level
    return "UNKNOWN"


# ---------------------------------------------------------------------------
# Template parsing -- Drain3 (preferred) or simple fallback
# ---------------------------------------------------------------------------

def parse_templates_drain3(messages: list[str]) -> tuple[dict[str, int], dict[int, str]]:
    """Use Drain3 to mine log templates. Returns (msg->cluster_id, cluster_id->template)."""
    config = TemplateMinerConfig()
    config.drain_sim_th = 0.5
    config.drain_depth = 4
    config.drain_max_children = 100
    miner = TemplateMiner(config=config)

    msg_to_cluster: dict[str, int] = {}
    for msg in messages:
        result = miner.add_log_message(msg)
        msg_to_cluster[msg] = result["cluster_id"]

    cluster_to_template: dict[int, str] = {}
    for cluster in miner.drain.clusters:
        cluster_to_template[cluster.cluster_id] = " ".join(cluster.log_template_tokens)

    return msg_to_cluster, cluster_to_template


def parse_templates_simple(messages: list[str]) -> tuple[dict[str, int], dict[int, str]]:
    """Fallback template parser: normalize numbers/hex/uuids to <*>, then group by string."""
    templates: dict[str, int] = {}
    template_strings: dict[int, str] = {}
    next_id = 1

    for msg in messages:
        normalized = _normalize_message(msg)
        if normalized not in templates:
            templates[normalized] = next_id
            template_strings[next_id] = normalized
            next_id += 1
        # Map original message to cluster ID of its normalized form
        # (multiple raw messages can map to the same template)

    msg_to_cluster: dict[str, int] = {}
    for msg in messages:
        normalized = _normalize_message(msg)
        msg_to_cluster[msg] = templates[normalized]

    return msg_to_cluster, template_strings


def _normalize_message(msg: str) -> str:
    """Replace variable tokens with <*> to create a template."""
    s = msg
    # UUIDs
    s = re.sub(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", "<*>", s, flags=re.I)
    # Hex strings (8+ chars)
    s = re.sub(r"\b0x[0-9a-fA-F]+\b", "<*>", s)
    # IP addresses
    s = re.sub(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", "<*>", s)
    # Numbers (standalone, including decimals and negative)
    s = re.sub(r"(?<=[=\s,:(])-?\d+\.?\d*(?=[,\s):\]]|$)", "<*>", s)
    s = re.sub(r"\b\d+\b", "<*>", s)
    return s


# ---------------------------------------------------------------------------
# Anomaly detection -- Isolation Forest (preferred) or z-score fallback
# ---------------------------------------------------------------------------

def detect_anomalies_iforest(
    feature_matrix: list[list[float]],
) -> list[tuple[int, float]]:
    """Use Isolation Forest to flag anomalous windows. Returns list of (window_idx, score)."""
    if not feature_matrix:
        return []
    X = np.array(feature_matrix)
    if X.shape[0] < 2:
        return []

    iso = IsolationForest(contamination="auto", random_state=42)
    predictions = iso.fit_predict(X)
    scores = iso.score_samples(X)

    anomalies = []
    for idx, (pred, score) in enumerate(zip(predictions, scores)):
        if pred == -1:
            anomalies.append((idx, float(score)))
    return anomalies


def detect_anomalies_zscore(
    feature_matrix: list[list[float]],
    threshold: float = 2.0,
) -> list[tuple[int, float]]:
    """Fallback: z-score based anomaly detection on total event count per window."""
    if not feature_matrix:
        return []
    totals = [sum(row) for row in feature_matrix]
    if len(totals) < 2:
        return []

    mean = sum(totals) / len(totals)
    variance = sum((t - mean) ** 2 for t in totals) / len(totals)
    std = math.sqrt(variance) if variance > 0 else 1.0

    anomalies = []
    for idx, total in enumerate(totals):
        z = (total - mean) / std
        if abs(z) > threshold:
            anomalies.append((idx, -abs(z)))  # negative = more anomalous (matches IF convention)
    return anomalies


# ---------------------------------------------------------------------------
# Window management
# ---------------------------------------------------------------------------

def create_time_windows(
    entries: list[dict], window_size_minutes: int
) -> list[tuple[int, int]]:
    """Create non-overlapping time windows (ns start, ns end) from log entries."""
    if not entries:
        return []
    min_ts = min(e["timestamp_ns"] for e in entries)
    max_ts = max(e["timestamp_ns"] for e in entries)
    delta_ns = window_size_minutes * 60 * 1_000_000_000
    windows = []
    current = min_ts
    while current < max_ts:
        end = current + delta_ns
        windows.append((current, min(end, max_ts + 1)))
        current = end
    return windows


def build_feature_matrix(
    entries: list[dict],
    windows: list[tuple[int, int]],
    msg_to_cluster: dict[str, int],
    cluster_ids: list[int],
) -> tuple[list[list[float]], list[list[int]]]:
    """Build a (num_windows x num_templates) count matrix.

    Returns (matrix, entries_by_window) where entries_by_window[w] is a list
    of entry indices belonging to window w. Uses O(1) arithmetic window
    assignment instead of O(N*W) brute-force scanning.
    """
    if not windows:
        return [], []

    cluster_to_col = {cid: idx for idx, cid in enumerate(cluster_ids)}
    num_cols = len(cluster_ids)
    num_windows = len(windows)
    min_ts = windows[0][0]
    delta_ns = windows[0][1] - windows[0][0]

    matrix = [[0.0] * num_cols for _ in range(num_windows)]
    entries_by_window: list[list[int]] = [[] for _ in range(num_windows)]

    for entry_idx, e in enumerate(entries):
        w_idx = int((e["timestamp_ns"] - min_ts) / delta_ns)
        w_idx = max(0, min(w_idx, num_windows - 1))
        entries_by_window[w_idx].append(entry_idx)
        cid = msg_to_cluster.get(e["message"])
        if cid is not None and cid in cluster_to_col:
            matrix[w_idx][cluster_to_col[cid]] += 1.0

    return matrix, entries_by_window


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def run_pipeline(entries: list[dict], window_size_minutes: int = 5) -> dict[str, Any]:
    """Run the full anomaly detection pipeline. Returns the output dict."""

    messages = [e["message"] for e in entries]

    # Step 1: Template parsing
    if HAS_DRAIN3:
        msg_to_cluster, cluster_to_template = parse_templates_drain3(messages)
        parser_name = "drain3"
    else:
        msg_to_cluster, cluster_to_template = parse_templates_simple(messages)
        parser_name = "simple"

    cluster_ids = sorted(set(msg_to_cluster.values()))

    # Step 2: Time windows
    windows = create_time_windows(entries, window_size_minutes)

    # Step 3: Feature matrix (O(N) via arithmetic window assignment)
    feature_matrix, entries_by_window = build_feature_matrix(
        entries, windows, msg_to_cluster, cluster_ids
    )

    # Step 4: Anomaly detection
    if HAS_SKLEARN:
        anomalies = detect_anomalies_iforest(feature_matrix)
    else:
        anomalies = detect_anomalies_zscore(feature_matrix)

    # Step 5: Build output (uses entries_by_window — no second O(N×W) scan)
    cluster_to_col = {cid: idx for idx, cid in enumerate(cluster_ids)}
    severity_order = {"CRITICAL": 0, "FATAL": 0, "ERROR": 1, "WARN": 2,
                      "INFO": 3, "UNKNOWN": 3, "DEBUG": 4, "TRACE": 5}
    anomalous_windows = []
    for win_idx, score in anomalies:
        w_start_ns, w_end_ns = windows[win_idx]
        w_start_dt = datetime.fromtimestamp(w_start_ns / 1e9, tz=timezone.utc)
        w_end_dt = datetime.fromtimestamp(w_end_ns / 1e9, tz=timezone.utc)

        # Gather templates in this window with counts
        row = feature_matrix[win_idx]
        templates_in_window = []
        for cid in cluster_ids:
            col = cluster_to_col[cid]
            count = int(row[col])
            if count <= 0:
                continue
            pattern = cluster_to_template.get(cid, f"template-{cid}")
            # Determine level from entries pre-assigned to this window
            level = "UNKNOWN"
            for ei in entries_by_window[win_idx]:
                e = entries[ei]
                if msg_to_cluster.get(e["message"]) == cid:
                    level = extract_log_level(e["message"])
                    if level in ("ERROR", "WARN", "FATAL", "CRITICAL"):
                        break
            templates_in_window.append({
                "pattern": pattern,
                "count": count,
                "level": level,
            })

        templates_in_window.sort(key=lambda t: (severity_order.get(t["level"], 9), -t["count"]))

        anomalous_windows.append({
            "start": w_start_dt.isoformat(),
            "end": w_end_dt.isoformat(),
            "score": round(score, 4),
            "templates": templates_in_window,
        })

    return {
        "anomalous_windows": anomalous_windows,
        "total_logs": len(entries),
        "total_templates": len(cluster_ids),
        "window_size_minutes": window_size_minutes,
        "parser": parser_name,
    }


def _read_entries(path: str | None) -> list[dict]:
    """Read JSONL log entries from a file path or stdin (if path is None)."""
    source = open(path) if path else sys.stdin
    entries: list[dict] = []
    try:
        for line in source:
            entry = parse_log_entry(line)
            if entry is not None:
                entries.append(entry)
    finally:
        if path:
            source.close()
    return entries


# ---------------------------------------------------------------------------
# Template novelty detection (--baseline mode)
# ---------------------------------------------------------------------------

_ERROR_LEVELS = {"ERROR", "WARN", "WARNING", "FATAL", "CRITICAL"}


# Threshold for count-ratio spike detection
_SPIKE_RATIO = 5.0   # incident count >= 5x baseline count
_SPIKE_MIN_COUNT = 3  # minimum incident count to consider

_MODULE_RE = re.compile(r"\[([a-zA-Z_][a-zA-Z0-9_.]+)\]")


def _find_sample(entries: list[dict], tpl: str, severity_filter: bool) -> tuple[str, str]:
    """Find a representative raw message and level for a normalized template."""
    for e in entries:
        level = extract_log_level(e["message"])
        if severity_filter and level not in _ERROR_LEVELS:
            continue
        if _normalize_message(e["message"]) == tpl or tpl in e["message"]:
            return e["message"][:300], level
    return tpl, "UNKNOWN"


def _count_templates(entries: list[dict], severity_filter: bool) -> dict[str, int]:
    """Return {normalized_template: count} for entries, optionally filtered by severity."""
    tpls: dict[str, int] = {}
    for e in entries:
        level = extract_log_level(e["message"])
        if severity_filter and level not in _ERROR_LEVELS:
            continue
        norm = _normalize_message(e["message"])
        tpls[norm] = tpls.get(norm, 0) + 1
    return tpls


def _extract_modules(entries: list[dict]) -> set[str]:
    """Extract unique logger/module names from log messages."""
    mods: set[str] = set()
    _level_names = {"INFO", "WARN", "WARNING", "ERROR", "DEBUG", "TRACE", "CRITICAL", "FATAL"}
    for e in entries:
        for m in _MODULE_RE.findall(e["message"]):
            if m not in _level_names:
                mods.add(m)
    return mods


def _extract_label_values(entries: list[dict], key: str) -> set[str]:
    """Extract unique values for a label key from entries."""
    return {e.get("labels", {}).get(key, "") for e in entries} - {""}


def run_template_novelty(
    incident_entries: list[dict],
    baseline_entries: list[dict],
    severity_filter: bool = True,
) -> dict[str, Any]:
    """Compare incident vs baseline log templates. Returns novel templates,
    count-ratio spikes, novel modules, and novel deployments.

    Shared by both local analysis (log_anomaly.py --baseline) and remote
    analysis (loki_novelty.py). Entries need only a "message" key; "labels"
    is optional (used for deployment novelty when available from Loki).

    Signals:
    - novel_templates:   ERROR/WARN templates absent from baseline (deadlocks, new errors)
    - spiked_templates:  ERROR/WARN templates present in both but count >= 5x baseline
    - novel_modules:     Python logger names that never fire during normal operation
    - novel_deployments: New deployment/service labels (unexpected restart / new component)
    """
    b_tpls = _count_templates(baseline_entries, severity_filter)
    i_tpls = _count_templates(incident_entries, severity_filter)

    # --- Novel templates ---
    novel = []
    for tpl, count in sorted(i_tpls.items(), key=lambda x: -x[1]):
        if tpl not in b_tpls:
            sample, level = _find_sample(incident_entries, tpl, severity_filter)
            novel.append({"pattern": tpl, "count": count, "level": level, "sample": sample})

    # --- Count-ratio spikes ---
    spiked = []
    for tpl, i_count in sorted(i_tpls.items(), key=lambda x: -x[1]):
        b_count = b_tpls.get(tpl, 0)
        if b_count > 0 and i_count >= _SPIKE_MIN_COUNT:
            ratio = i_count / b_count
            if ratio >= _SPIKE_RATIO:
                sample, level = _find_sample(incident_entries, tpl, severity_filter)
                spiked.append({
                    "pattern": tpl, "incident_count": i_count,
                    "baseline_count": b_count, "ratio": round(ratio, 1),
                    "level": level, "sample": sample,
                })

    # --- Novel modules ---
    novel_modules = sorted(_extract_modules(incident_entries) - _extract_modules(baseline_entries))

    # --- Novel deployments (from Loki labels, if present) ---
    novel_deployments = sorted(
        _extract_label_values(incident_entries, "deployment_name")
        - _extract_label_values(baseline_entries, "deployment_name")
    )

    return {
        "mode": "template_novelty",
        "severity_filter": severity_filter,
        "baseline_templates": len(b_tpls),
        "incident_templates": len(i_tpls),
        "novel_templates": novel,
        "spiked_templates": spiked,
        "novel_modules": novel_modules,
        "novel_deployments": novel_deployments,
        "baseline_logs": len(baseline_entries),
        "incident_logs": len(incident_entries),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="ML anomaly detection on log lines")
    parser.add_argument("--window-size", type=int, default=5, help="Time window in minutes (default: 5)")
    parser.add_argument(
        "--baseline", type=str, default=None, metavar="FILE",
        help="JSONL file of baseline logs. Enables template novelty mode: "
             "compares stdin (incident) against baseline, reports novel "
             "ERROR/WARN/FATAL templates. Use --no-severity-filter to include all levels.",
    )
    parser.add_argument(
        "--no-severity-filter", action="store_true",
        help="In --baseline mode, compare ALL templates, not just ERROR/WARN/FATAL. "
             "Warning: produces many false positives from normal SQL query variation.",
    )
    args = parser.parse_args()

    # Read incident logs from stdin
    incident_entries = _read_entries(None)

    if not incident_entries:
        json.dump({
            "anomalous_windows": [] if not args.baseline else None,
            "novel_templates": [] if args.baseline else None,
            "total_logs": 0,
            "total_templates": 0,
        }, sys.stdout, indent=2)
        print()
        sys.exit(2)

    incident_entries.sort(key=lambda e: e["timestamp_ns"])

    if args.baseline:
        # Template novelty mode
        baseline_entries = _read_entries(args.baseline)
        baseline_entries.sort(key=lambda e: e["timestamp_ns"])
        result = run_template_novelty(
            incident_entries,
            baseline_entries,
            severity_filter=not args.no_severity_filter,
        )
    else:
        # Original volume anomaly mode
        result = run_pipeline(incident_entries, window_size_minutes=args.window_size)

    json.dump(result, sys.stdout, indent=2)
    print()
    sys.exit(0)


if __name__ == "__main__":
    main()
