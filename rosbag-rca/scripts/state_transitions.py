#!/usr/bin/env python3
"""Detect state transitions and anomalies in a topic field over time.

Watches a field and reports every change in value (for discrete fields like status)
or threshold crossings (for continuous fields like velocity, covariance).

Usage:
    python3 state_transitions.py <bag_path> --topic TOPIC --field FIELD
        --window START END [--mode discrete|threshold] [--threshold VALUE] [--context-fields FIELD ...]

Examples:
    # Track status changes
    python3 state_transitions.py robot.bag --topic /robot24/estimated_state --field status \\
        --window 04:49:28 04:49:40 --mode discrete \\
        --context-fields pose.pose.position.y twist.twist.linear.y

    # Track when velocity crosses below -0.1
    python3 state_transitions.py robot.bag --topic /robot24/estimated_state --field twist.twist.linear.y \\
        --window 04:49:30 04:49:38 --mode threshold --threshold -0.1 \\
        --context-fields status pose.pose.position.y

    # Track covariance going above 0.001
    python3 state_transitions.py robot.bag --topic /robot24/estimated_state --field pose_covariance[1] \\
        --window 04:49:30 04:49:38 --mode threshold --threshold 0.001
"""
import argparse
import math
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
    obj = msg
    for part in path.split("."):
        match = re.match(r"(\w+)\[(\d+)\]", part)
        if match:
            obj = getattr(obj, match.group(1))[int(match.group(2))]
        else:
            obj = getattr(obj, part)
    return obj


def fmt_val(v):
    if isinstance(v, float):
        if math.isinf(v):
            return "inf" if v > 0 else "-inf"
        if math.isnan(v):
            return "NaN"
        return f"{v:.4f}"
    return str(v)


def detect_transitions(bag_path, topic, field, window_start, window_end,
                        mode, threshold, context_fields):
    if window_start >= window_end:
        print(f"Error: window_start ({ts_to_str(window_start)}) >= window_end ({ts_to_str(window_end)})")
        return

    try:
        bag = rosbag.Bag(bag_path)
    except IOError:
        print(f"Error: bag file not found: {bag_path}")
        return

    with bag:
      print(f"\n{'=' * 100}")
      print(f"STATE TRANSITIONS: {topic} -> {field}")
      print(f"Mode: {mode}" + (f"  Threshold: {threshold}" if mode == "threshold" else ""))
      print(f"Window: {ts_to_str(window_start)} -> {ts_to_str(window_end)}")
      print(f"{'=' * 100}")

      ctx_labels = [f.split(".")[-1] if len(f) > 15 else f for f in (context_fields or [])]
      hdr = f"{'time':>14s} | {'event':<25s} | {field.split('.')[-1]:>15s}"
      for cl in ctx_labels:
          hdr += f" | {cl:>15s}"
      print(hdr)
      print("-" * len(hdr))

      prev_val = None
      prev_above = None
      transition_count = 0
      skipped_count = 0

      for _, msg, t in bag.read_messages(topics=[topic]):
          ts = t.to_sec()
          sod = ts % 86400
          if sod < window_start or sod > window_end:
              continue

          try:
              val = get_field(msg, field)
          except Exception:
              skipped_count += 1
              continue

          event = None

          if mode == "discrete":
              if prev_val is not None and val != prev_val:
                  event = f"{fmt_val(prev_val)} -> {fmt_val(val)}"
                  transition_count += 1
              elif prev_val is None:
                  event = f"initial: {fmt_val(val)}"
          elif mode == "threshold":
              above = val >= threshold
              if prev_above is not None and above != prev_above:
                  direction = "CROSSED ABOVE" if above else "CROSSED BELOW"
                  event = f"{direction} {threshold}"
                  transition_count += 1
              elif prev_above is None:
                  state = "above" if above else "below"
                  event = f"initial: {state} {threshold}"
              prev_above = above

          if event:
              row = f"{ts_to_str(sod)} | {event:<25s} | {fmt_val(val):>15s}"
              for cf in (context_fields or []):
                  try:
                      cv = get_field(msg, cf)
                      row += f" | {fmt_val(cv):>15s}"
                  except Exception:
                      row += f" | {'N/A':>15s}"
              print(row)

          prev_val = val

      print(f"\nTotal transitions: {transition_count}")
      if skipped_count > 0:
          print(f"Skipped messages (field extraction failed): {skipped_count}")


def main():
    parser = argparse.ArgumentParser(description="Detect state transitions in rosbag topic field")
    parser.add_argument("bag", help="Path to .bag file")
    parser.add_argument("--topic", required=True, help="Topic name")
    parser.add_argument("--field", required=True, help="Dot-separated field path")
    parser.add_argument("--window", nargs=2, metavar=("START", "END"), required=True,
                        help="Time window as HH:MM:SS")
    parser.add_argument("--mode", choices=["discrete", "threshold"], default="discrete",
                        help="Detection mode: discrete (value changes) or threshold (crossing)")
    parser.add_argument("--threshold", type=float, default=0.0,
                        help="Threshold value for threshold mode")
    parser.add_argument("--context-fields", nargs="*", default=None,
                        help="Additional fields to show alongside transitions")
    args = parser.parse_args()

    ws = parse_hhmmss(args.window[0])
    we = parse_hhmmss(args.window[1])
    detect_transitions(args.bag, args.topic, args.field, ws, we,
                       args.mode, args.threshold, args.context_fields)


if __name__ == "__main__":
    main()
