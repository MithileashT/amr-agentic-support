#!/usr/bin/env python3
"""Check topic frequency, timing gaps, and data health for one or more topics.

Usage:
    python3 frequency_check.py <bag_path> --topics TOPIC [TOPIC ...] [--gap-threshold MS] [--window START END]

Examples:
    python3 frequency_check.py robot.bag --topics /robot24/sensorbars /robot24/odom
    python3 frequency_check.py robot.bag --topics /robot24/sensorbars --gap-threshold 50 --window 04:49:28 04:49:40
"""
import argparse

import numpy as np
import rosbag


def parse_hhmmss(s):
    """Parse HH:MM:SS or HH:MM:SS.sss to seconds-of-day."""
    parts = s.split(":")
    h, m = int(parts[0]), int(parts[1])
    sec = float(parts[2])
    return h * 3600 + m * 60 + sec


def ts_to_str(ts):
    h = int(ts // 3600) % 24
    m = int(ts % 3600) // 60
    s = ts % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}"


def check_frequency(bag_path, topics, gap_threshold_ms=50.0, window_start=None, window_end=None):
    if window_start is not None and window_end is not None and window_start >= window_end:
        print(f"Error: window_start ({ts_to_str(window_start)}) >= window_end ({ts_to_str(window_end)})")
        return

    try:
        bag = rosbag.Bag(bag_path)
    except IOError:
        print(f"Error: bag file not found: {bag_path}")
        return

    with bag:
      for topic in topics:
        timestamps = []
        for _, msg, t in bag.read_messages(topics=[topic]):
            ts = t.to_sec()
            sod = ts % 86400  # seconds of day
            if window_start is not None and sod < window_start:
                continue
            if window_end is not None and sod > window_end:
                continue
            timestamps.append(ts)

        if len(timestamps) == 0:
            print(f"\n[{topic}]  0 messages in window")
            continue
        if len(timestamps) < 2:
            print(f"\n[{topic}]  Messages: {len(timestamps)} — insufficient for analysis")
            continue

        timestamps = np.array(timestamps)
        dts = np.diff(timestamps) * 1000  # ms

        freq = 1000.0 / np.mean(dts)
        gaps = np.where(dts > gap_threshold_ms)[0]

        print(f"\n{'=' * 90}")
        print(f"TOPIC: {topic}")
        print(f"{'=' * 90}")
        print(f"  Messages:    {len(timestamps)}")
        print(f"  Time range:  {ts_to_str(timestamps[0])} -> {ts_to_str(timestamps[-1])}")
        print(f"  Frequency:   {freq:.1f} Hz")
        print(f"  dt (ms):     mean={np.mean(dts):.2f}  std={np.std(dts):.2f}  min={np.min(dts):.2f}  max={np.max(dts):.2f}")
        print(f"  Gaps >{gap_threshold_ms}ms: {len(gaps)}")

        if len(gaps) > 0:
            print(f"\n  Gap details (>{gap_threshold_ms}ms):")
            for idx in gaps[:20]:  # cap at 20
                t_before = ts_to_str(timestamps[idx])
                t_after = ts_to_str(timestamps[idx + 1])
                print(f"    {t_before} -> {t_after}  ({dts[idx]:.1f} ms)")
            if len(gaps) > 20:
                print(f"    ... and {len(gaps) - 20} more")

        # Distribution histogram
        pcts = np.percentile(dts, [1, 5, 25, 50, 75, 95, 99])
        print(f"\n  Percentiles (ms):  p1={pcts[0]:.2f}  p5={pcts[1]:.2f}  p25={pcts[2]:.2f}  "
              f"p50={pcts[3]:.2f}  p75={pcts[4]:.2f}  p95={pcts[5]:.2f}  p99={pcts[6]:.2f}")


def main():
    parser = argparse.ArgumentParser(description="Check topic frequency and gaps in a rosbag")
    parser.add_argument("bag", help="Path to .bag file")
    parser.add_argument("--topics", nargs="+", required=True, help="Topic names to analyze")
    parser.add_argument("--gap-threshold", type=float, default=50.0, help="Gap threshold in ms (default: 50)")
    parser.add_argument("--window", nargs=2, metavar=("START", "END"),
                        help="Time window as HH:MM:SS (e.g., 04:49:28 04:49:40)")
    args = parser.parse_args()

    ws, we = None, None
    if args.window:
        ws = parse_hhmmss(args.window[0])
        we = parse_hhmmss(args.window[1])

    check_frequency(args.bag, args.topics, args.gap_threshold, ws, we)


if __name__ == "__main__":
    main()
