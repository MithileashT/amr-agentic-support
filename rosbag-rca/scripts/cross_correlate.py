#!/usr/bin/env python3
"""Correlate multiple topics in synchronized time buckets.

Divides a time window into fixed-width buckets and computes per-topic statistics
(message count, mean/min/max of a chosen field) in each bucket. Useful for comparing
data rates and values across topics.

Usage:
    python3 cross_correlate.py <bag_path> --window START END --bucket-ms MS
        --topic-fields TOPIC:FIELD [TOPIC:FIELD ...]

Examples:
    python3 cross_correlate.py robot.bag \\
        --window 04:49:28 04:49:40 --bucket-ms 100 \\
        --topic-fields "/robot24/sensorbars:count" \\
                        "/robot24/estimated_state:twist.twist.linear.y" \\
                        "/robot24/cmd_vel_navigation:linear.y"

    # Use "count" as the field to just count messages per bucket.
"""
import argparse
import math
import os
import re

import numpy as np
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
    # Returns None for "count" so callers can tally messages without extracting a value.
    # All other fields are coerced to float() because this script performs numeric
    # aggregation (mean/min/max) across time buckets, unlike scripts that only display
    # raw values.
    if path == "count":
        return None  # special: just count messages
    obj = msg
    for part in path.split("."):
        match = re.match(r"(\w+)\[(\d+)\]", part)
        if match:
            obj = getattr(obj, match.group(1))[int(match.group(2))]
        else:
            obj = getattr(obj, part)
    return float(obj)


def correlate(bag_path, window_start, window_end, bucket_ms, topic_fields):
    if bucket_ms <= 0:
        print(f"ERROR: --bucket-ms must be > 0, got {bucket_ms}")
        return
    if window_start >= window_end:
        print(f"ERROR: window start ({ts_to_str(window_start)}) must be before end ({ts_to_str(window_end)})")
        return
    if not os.path.isfile(bag_path):
        print(f"ERROR: bag file not found: {bag_path}")
        return

    bucket_sec = bucket_ms / 1000.0
    n_buckets = int(math.ceil((window_end - window_start) / bucket_sec))

    # Parse topic:field pairs
    pairs = []
    all_topics = []
    for tf in topic_fields:
        if ":" not in tf:
            raise ValueError(f"Expected TOPIC:FIELD format, got: {tf}")
        topic, field = tf.split(":", 1)
        pairs.append((topic, field))
        if topic not in all_topics:
            all_topics.append(topic)

    # Collect data into buckets
    # bucket_data[pair_idx][bucket_idx] = list of values
    bucket_data = [[[] for _ in range(n_buckets)] for _ in pairs]

    try:
        with rosbag.Bag(bag_path) as bag:
            for topic, msg, t in bag.read_messages(topics=all_topics):
                ts = t.to_sec()
                sod = ts % 86400
                if sod < window_start or sod > window_end:
                    continue
                bucket_idx = int((sod - window_start) / bucket_sec)
                if bucket_idx >= n_buckets:
                    bucket_idx = n_buckets - 1

                for pi, (pt, pf) in enumerate(pairs):
                    if topic == pt:
                        try:
                            val = get_field(msg, pf)
                            bucket_data[pi][bucket_idx].append(val)
                        except Exception:
                            bucket_data[pi][bucket_idx].append(None)
    except Exception as e:
        print(f"ERROR: failed to open bag file: {e}")
        return

    # Print results
    print(f"\n{'=' * (30 + 30 * len(pairs))}")
    print(f"CROSS-CORRELATION  (bucket={bucket_ms}ms, window={ts_to_str(window_start)} -> {ts_to_str(window_end)})")
    print(f"{'=' * (30 + 30 * len(pairs))}")

    # Header
    hdr = f"{'bucket_start':>14s} |"
    for topic, field in pairs:
        short_topic = topic.split("/")[-1]
        label = f"{short_topic}:{field}"
        if len(label) > 26:
            label = label[:23] + "..."
        hdr += f" {label:>28s}"
    print(hdr)

    sub_hdr = f"{'':>14s} |"
    for _ in pairs:
        sub_hdr += f" {'cnt  mean    min    max':>28s}"
    print(sub_hdr)
    print("-" * (30 + 30 * len(pairs)))

    for bi in range(n_buckets):
        bucket_start = window_start + bi * bucket_sec
        row = f"{ts_to_str(bucket_start)} |"
        for pi, (pt, pf) in enumerate(pairs):
            values = bucket_data[pi][bi]
            cnt = len(values)
            if pf == "count":
                row += f" {cnt:>3d}{' ':>25s}"
            elif cnt == 0:
                row += f" {'---':>28s}"
            else:
                nums = [v for v in values if v is not None]
                if nums:
                    mn = np.mean(nums)
                    mi = np.min(nums)
                    mx = np.max(nums)
                    row += f" {cnt:>3d} {mn:>7.3f} {mi:>7.3f} {mx:>7.3f}"
                else:
                    row += f" {cnt:>3d}{' N/A':>25s}"
        print(row)


def main():
    parser = argparse.ArgumentParser(description="Cross-correlate topics in time buckets")
    parser.add_argument("bag", help="Path to .bag file")
    parser.add_argument("--window", nargs=2, metavar=("START", "END"), required=True,
                        help="Time window as HH:MM:SS")
    parser.add_argument("--bucket-ms", type=int, default=100, help="Bucket width in ms (default: 100)")
    parser.add_argument("--topic-fields", nargs="+", required=True,
                        help="TOPIC:FIELD pairs (use 'count' for message count)")
    args = parser.parse_args()

    ws = parse_hhmmss(args.window[0])
    we = parse_hhmmss(args.window[1])
    correlate(args.bag, ws, we, args.bucket_ms, args.topic_fields)


if __name__ == "__main__":
    main()
