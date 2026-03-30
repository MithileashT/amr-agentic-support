#!/usr/bin/env python3
"""Extract /rosout or /rosout_agg messages from a rosbag with severity filtering and time windowing.

rosout messages are rosgraph_msgs/Log — human-readable text logs published by every ROS node.
They contain the node name, severity level, source file:line, and a free-text message.
This makes them ideal for LLM-based triage: the text directly describes what went wrong.

Usage:
    python3 rosout_extract.py <bag_path> [--window START END] [--min-level LEVEL]
        [--node-filter REGEX] [--keyword WORD ...] [--context-secs N]

Levels: DEBUG=1, INFO=2, WARN=4, ERROR=8, FATAL=16

Examples:
    # All WARN+ messages in the bag (fast triage overview)
    python3 rosout_extract.py robot.bag --min-level WARN

    # Everything around a known incident
    python3 rosout_extract.py robot.bag --window 09:01:00 09:02:30 --min-level INFO

    # Only estimator/controller messages at ERROR+
    python3 rosout_extract.py robot.bag --min-level ERROR \\
        --node-filter "estimator|controller|movement_state"

    # Search for specific keywords at any severity
    python3 rosout_extract.py robot.bag --keyword "slip" "non-finite" "covariance"

    # Auto-detect incident: find ERROR/FATAL burst and show context
    python3 rosout_extract.py robot.bag --min-level ERROR --context-secs 10
"""
import argparse
import re
from collections import defaultdict

import rosbag


LEVEL_MAP = {1: "DEBUG", 2: "INFO", 4: "WARN", 8: "ERROR", 16: "FATAL"}
LEVEL_NAME_TO_INT = {v: k for k, v in LEVEL_MAP.items()}
LEVEL_NAME_TO_INT.update({"WARNING": 4})  # alias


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


def find_rosout_topics(bag):
    """Find /rosout and /rosout_agg topics in the bag."""
    info = bag.get_type_and_topic_info()
    topics = info[1]
    rosout_topics = []
    for t in sorted(topics.keys()):
        if "rosout" in t.lower():
            ti = topics[t]
            rosout_topics.append((t, ti.message_count, ti.msg_type))
    return rosout_topics


def extract_rosout(bag_path, window=None, min_level=4, node_filter=None,
                   keywords=None, context_secs=0, summary=True):
    try:
        bag = rosbag.Bag(bag_path)
    except IOError:
        print(f"Error: bag file not found: {bag_path}")
        return

    with bag:
        start_time = bag.get_start_time()
        end_time = bag.get_end_time()
        duration = end_time - start_time

        # Find rosout topics
        rosout_topics = find_rosout_topics(bag)
        if not rosout_topics:
            print("=" * 80)
            print("NO /rosout or /rosout_agg topics found in this bag.")
            print("The bag recorder may have excluded rosout from the topic list.")
            print(f"Bag: {bag_path}")
            print(f"Duration: {duration:.1f}s ({ts_to_str(start_time)} -> {ts_to_str(end_time)})")
            print("=" * 80)
            return

        # Report what we found
        print("=" * 80)
        print(f"BAG: {bag_path}")
        print(f"Duration: {duration:.1f}s ({ts_to_str(start_time)} -> {ts_to_str(end_time)})")
        print()
        print("ROSOUT TOPICS:")
        topic_names = []
        for t, count, msg_type in rosout_topics:
            print(f"  {t}: {count} msgs ({msg_type})")
            topic_names.append(t)
        print()

        # Resolve time window
        import rospy
        win_start = None
        win_end = None
        if window:
            w_start_sec = parse_hhmmss(window[0])
            w_end_sec = parse_hhmmss(window[1])
            # Map to bag time
            bag_start_hms = start_time % 86400
            offset_start = w_start_sec - bag_start_hms
            offset_end = w_end_sec - bag_start_hms
            # Handle day wrap
            if offset_start < -43200:
                offset_start += 86400
            if offset_end < -43200:
                offset_end += 86400
            win_start = rospy.Time.from_sec(start_time + offset_start)
            win_end = rospy.Time.from_sec(start_time + offset_end)
            print(f"WINDOW: {window[0]} to {window[1]}")
            print()

        # Compile node filter
        node_re = None
        if node_filter:
            try:
                node_re = re.compile(node_filter, re.IGNORECASE)
            except re.error as e:
                print(f"Error: invalid --node-filter regex '{node_filter}': {e}")
                return

        # Compile keyword patterns
        keyword_patterns = []
        if keywords:
            for kw in keywords:
                try:
                    keyword_patterns.append(re.compile(re.escape(kw), re.IGNORECASE))
                except re.error:
                    keyword_patterns.append(None)

        # == PASS 1: Collect all matching messages ==
        all_msgs = []
        level_counts = defaultdict(int)
        node_counts = defaultdict(int)
        total_read = 0

        for topic, msg, t in bag.read_messages(topics=topic_names,
                                                start_time=win_start,
                                                end_time=win_end):
            total_read += 1
            ts = t.to_sec()
            level = msg.level
            name = msg.name
            text = msg.msg

            level_counts[level] += 1
            node_counts[name] += 1

            # Apply filters
            if level < min_level:
                # Unless keyword match overrides
                if not keyword_patterns:
                    continue
                if not any(kp and kp.search(text) for kp in keyword_patterns):
                    continue

            if node_re and not node_re.search(name):
                continue

            if keyword_patterns and level < min_level:
                # Already handled above — this msg matched by keyword
                pass

            all_msgs.append((ts, level, name, text, getattr(msg, 'file', ''), getattr(msg, 'line', 0)))

        # == CONTEXT: If --context-secs, find earliest ERROR/FATAL and expand window ==
        if context_secs > 0 and all_msgs:
            error_msgs = [(ts, lvl, n, txt, f, ln) for ts, lvl, n, txt, f, ln in all_msgs if lvl >= 8]
            if error_msgs:
                first_error_ts = error_msgs[0][0]
                ctx_start = first_error_ts - context_secs
                ctx_end = error_msgs[-1][0] + context_secs
                # Re-collect with expanded window and lowered level
                expanded = []
                for topic, msg, t in bag.read_messages(topics=topic_names,
                                                        start_time=rospy.Time.from_sec(ctx_start),
                                                        end_time=rospy.Time.from_sec(ctx_end)):
                    ts = t.to_sec()
                    if msg.level >= 2:  # INFO+
                        if node_re and not node_re.search(msg.name):
                            continue
                        expanded.append((ts, msg.level, msg.name, msg.msg,
                                         getattr(msg, 'file', ''), getattr(msg, 'line', 0)))
                if expanded:
                    print(f"CONTEXT MODE: Showing INFO+ messages from {context_secs}s before first ERROR "
                          f"to {context_secs}s after last ERROR")
                    print(f"  First ERROR at {ts_to_str(first_error_ts)}, "
                          f"context window: {ts_to_str(ctx_start)} to {ts_to_str(ctx_end)}")
                    print()
                    all_msgs = expanded

        # == SUMMARY ==
        if summary:
            print(f"TOTAL rosout messages in range: {total_read}")
            print()
            print("SEVERITY BREAKDOWN:")
            for lvl in sorted(level_counts.keys()):
                lvl_name = LEVEL_MAP.get(lvl, str(lvl))
                marker = " <<<" if lvl >= 8 else ""
                print(f"  {lvl_name:6s}: {level_counts[lvl]:6d}{marker}")
            print()

            # Top nodes by message count
            top_nodes = sorted(node_counts.items(), key=lambda x: -x[1])[:15]
            print("TOP NODES (by message count):")
            for name, count in top_nodes:
                print(f"  {count:6d}  {name}")
            print()

            # Highlight ERROR/FATAL nodes
            error_nodes = defaultdict(int)
            for ts, lvl, name, text, fpath, line in all_msgs:
                if lvl >= 8:
                    error_nodes[name] += 1
            if error_nodes:
                print("NODES WITH ERROR/FATAL:")
                for name, count in sorted(error_nodes.items(), key=lambda x: -x[1]):
                    print(f"  {count:4d}  {name}")
                print()

        # == MESSAGES ==
        print("=" * 80)
        min_level_name = LEVEL_MAP.get(min_level, str(min_level))
        filter_desc = f"level>={min_level_name}"
        if node_filter:
            filter_desc += f", node=~/{node_filter}/"
        if keywords:
            filter_desc += f", keywords={keywords}"
        print(f"MESSAGES ({len(all_msgs)} matching: {filter_desc}):")
        print("-" * 80)

        for ts, level, name, text, fpath, line in all_msgs:
            lvl_name = LEVEL_MAP.get(level, str(level))
            # Truncate very long messages but keep enough for LLM context
            if len(text) > 500:
                text = text[:500] + "..."
            # Include source file:line if available (very useful for code tracing)
            src = ""
            if fpath and line:
                # Shorten path — just keep last 2 components
                parts = fpath.split("/")
                short_path = "/".join(parts[-2:]) if len(parts) > 2 else fpath
                src = f" ({short_path}:{line})"
            print(f"[{ts_to_str(ts)}] {lvl_name:5s} [{name}]{src}: {text}")

        print("-" * 80)
        print(f"END ({len(all_msgs)} messages)")
        print("=" * 80)


def main():
    parser = argparse.ArgumentParser(
        description="Extract /rosout messages from a rosbag with severity filtering.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Levels: DEBUG=1, INFO=2, WARN=4, ERROR=8, FATAL=16

This script auto-detects /rosout and /rosout_agg topics in the bag.
Messages include the node name, severity, source file:line, and text.

For LLM-based RCA triage, start with:
    --min-level WARN              # fast overview of what went wrong
    --min-level ERROR --context-secs 10  # auto-detect incident with surrounding context
""")
    parser.add_argument("bag_path", help="Path to the rosbag file")
    parser.add_argument("--window", nargs=2, metavar=("START", "END"),
                        help="Time window (HH:MM:SS or HH:MM:SS.mmm, UTC of-day)")
    parser.add_argument("--min-level", default="WARN",
                        help="Minimum severity: DEBUG, INFO, WARN, ERROR, FATAL (default: WARN)")
    parser.add_argument("--node-filter", metavar="REGEX",
                        help="Only show messages from nodes matching this regex")
    parser.add_argument("--keyword", nargs="+", metavar="WORD",
                        help="Also include messages (at any level) containing these keywords")
    parser.add_argument("--context-secs", type=float, default=0, metavar="N",
                        help="Show INFO+ messages N seconds before first and after last ERROR/FATAL")
    parser.add_argument("--no-summary", action="store_true",
                        help="Skip the summary section, only print messages")

    args = parser.parse_args()

    # Resolve min-level
    level_str = args.min_level.upper()
    if level_str in LEVEL_NAME_TO_INT:
        min_level = LEVEL_NAME_TO_INT[level_str]
    else:
        try:
            min_level = int(level_str)
        except ValueError:
            print(f"Error: unknown level '{args.min_level}'. Use DEBUG, INFO, WARN, ERROR, or FATAL.")
            return

    extract_rosout(
        bag_path=args.bag_path,
        window=args.window,
        min_level=min_level,
        node_filter=args.node_filter,
        keywords=args.keyword,
        context_secs=args.context_secs,
        summary=not args.no_summary,
    )


if __name__ == "__main__":
    main()
