#!/usr/bin/env python3
"""Extract topic data in a time window with configurable field extraction and anomaly markers.

Usage:
    python3 timeline_extract.py <bag_path> --topics TOPIC [TOPIC ...] --window START END
        [--fields FIELD_SPEC] [--sample-rate N] [--anomaly EXPR]

Field specs are dot-separated paths into the message, e.g.:
    "twist.twist.linear.x" or "pose.pose.position.y" or "status"

Examples:
    python3 timeline_extract.py robot.bag \\
        --topics /robot24/estimated_state \\
        --window 04:49:28 04:49:40 \\
        --fields status pose.pose.position.x pose.pose.position.y twist.twist.linear.x twist.twist.linear.y \\
        --sample-rate 5 \\
        --anomaly "status != 0" "twist.twist.linear.y < -0.1"

    python3 timeline_extract.py robot.bag \\
        --topics /robot24/cmd_vel_navigation \\
        --window 04:49:30 04:49:38 \\
        --fields linear.x linear.y angular.z
"""
import argparse
import math
import operator
import re

import rosbag


def parse_hhmmss(s):
    parts = s.split(":")
    h, m = int(parts[0]), int(parts[1])
    sec = float(parts[2])
    return h * 3600 + m * 60 + sec


def ts_to_str(ts):
    h = int(ts // 3600) % 24
    m = int(ts % 3600) // 60
    s = ts % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}"


def get_field(msg, path):
    """Navigate dotted field path to extract value from a ROS message."""
    obj = msg
    for part in path.split("."):
        # Handle array indexing like "covariance[0]"
        match = re.match(r"(\w+)\[(\d+)\]", part)
        if match:
            obj = getattr(obj, match.group(1))[int(match.group(2))]
        else:
            obj = getattr(obj, part)
    return obj


def parse_anomaly(expr):
    """Parse a simple anomaly expression like 'status != 0' or 'twist.twist.linear.y < -0.1'."""
    ops = {
        "!=": operator.ne, "==": operator.eq,
        "<": operator.lt, "<=": operator.le,
        ">": operator.gt, ">=": operator.ge,
    }
    for op_str in sorted(ops.keys(), key=len, reverse=True):
        if op_str in expr:
            parts = expr.split(op_str, 1)
            field = parts[0].strip()
            val_str = parts[1].strip()
            try:
                val = int(val_str)
            except ValueError:
                val = float(val_str)
            return field, ops[op_str], val, expr
    raise ValueError(f"Cannot parse anomaly expression: {expr}")


def fmt_val(v):
    """Format a value for display."""
    if isinstance(v, float):
        if math.isinf(v):
            return "inf" if v > 0 else "-inf"
        if math.isnan(v):
            return "NaN"
        return f"{v:.4f}"
    return str(v)


def extract_timeline(bag_path, topics, window_start, window_end, fields, sample_rate, anomalies):
    if window_start >= window_end:
        print(f"Error: window_start ({ts_to_str(window_start)}) >= window_end ({ts_to_str(window_end)})")
        return

    if sample_rate is not None and sample_rate <= 0:
        print(f"Error: --sample-rate must be > 0 (got {sample_rate})")
        return

    try:
        bag = rosbag.Bag(bag_path)
    except IOError:
        print(f"Error: bag file not found: {bag_path}")
        return

    with bag:
      parsed_anomalies = [parse_anomaly(a) for a in anomalies] if anomalies else []

      for topic in topics:
        print(f"\n{'=' * 120}")
        print(f"TOPIC: {topic}  (window: {ts_to_str(window_start)} -> {ts_to_str(window_end)})")
        print(f"{'=' * 120}")

        # Auto-discover fields if not specified
        auto_fields = fields
        if not auto_fields:
            # Read one message to discover structure
            for _, msg, _ in bag.read_messages(topics=[topic]):
                auto_fields = _discover_leaf_fields(msg, max_depth=3)
                break
            if not auto_fields:
                print("  No messages found")
                continue
            print(f"  Auto-discovered fields: {', '.join(auto_fields)}")

        # Header
        hdr = f"{'time':>14s} |"
        for f in auto_fields:
            label = f.split(".")[-1] if len(f) > 12 else f
            hdr += f" {label:>12s}"
        hdr += " | markers"
        print(hdr)
        print("-" * len(hdr))

        count = 0
        for _, msg, t in bag.read_messages(topics=[topic]):
            ts = t.to_sec()
            sod = ts % 86400
            if sod < window_start or sod > window_end:
                continue

            count += 1
            # Check anomalies
            markers = []
            for field, op_fn, threshold, expr_str in parsed_anomalies:
                try:
                    val = get_field(msg, field)
                    if op_fn(val, threshold):
                        markers.append(expr_str)
                except Exception:
                    pass

            # Sampling: print every Nth message, or any anomaly
            if sample_rate and count % sample_rate != 0 and not markers:
                continue

            row = f"{ts_to_str(sod)} |"
            for f in auto_fields:
                try:
                    val = get_field(msg, f)
                    row += f" {fmt_val(val):>12s}"
                except Exception:
                    row += f" {'N/A':>12s}"
            if markers:
                row += f" | <<<< {'; '.join(markers)}"
            print(row)

        if count == 0:
            print("  0 messages in window")


def _discover_leaf_fields(msg, prefix="", max_depth=3):
    """Auto-discover printable leaf fields in a ROS message."""
    if max_depth <= 0:
        return []
    fields = []
    for slot in msg.__slots__:
        val = getattr(msg, slot)
        full = f"{prefix}{slot}" if not prefix else f"{prefix}.{slot}"
        if isinstance(val, (int, float, bool)):
            fields.append(full)
        elif isinstance(val, (list, tuple)):
            if len(val) > 0 and isinstance(val[0], (int, float)):
                fields.append(f"{full}[0]")  # just show first element
            # skip large nested arrays
        elif hasattr(val, "__slots__"):
            fields.extend(_discover_leaf_fields(val, full + ".", max_depth - 1))
    return fields[:15]  # cap at 15 fields


def main():
    parser = argparse.ArgumentParser(description="Extract topic data in a time window")
    parser.add_argument("bag", help="Path to .bag file")
    parser.add_argument("--topics", nargs="+", required=True, help="Topic names")
    parser.add_argument("--window", nargs=2, metavar=("START", "END"), required=True,
                        help="Time window as HH:MM:SS")
    parser.add_argument("--fields", nargs="*", default=None,
                        help="Dot-separated field paths (auto-discovered if omitted)")
    parser.add_argument("--sample-rate", type=int, default=1,
                        help="Print every Nth message (1=all, 5=every 5th). Anomalies always printed.")
    parser.add_argument("--anomaly", nargs="*", default=None,
                        help="Anomaly expressions, e.g. 'status != 0' 'twist.twist.linear.y < -0.1'")
    args = parser.parse_args()

    ws = parse_hhmmss(args.window[0])
    we = parse_hhmmss(args.window[1])
    extract_timeline(args.bag, args.topics, ws, we, args.fields, args.sample_rate, args.anomaly)


if __name__ == "__main__":
    main()
