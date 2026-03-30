#!/usr/bin/env python3
"""Inspect a rosbag: list topics, message types, frequencies, and time range.

Usage:
    python3 bag_inspect.py <bag_path> [--topic-filter REGEX] [--top N]

Examples:
    python3 bag_inspect.py robot.bag
    python3 bag_inspect.py robot.bag --topic-filter "/robot24/(estimated|odom)"
    python3 bag_inspect.py robot.bag --top 10
"""
import argparse
import re
from collections import defaultdict

import rosbag


def ts_to_str(ts):
    h = int(ts // 3600) % 24
    m = int(ts % 3600) // 60
    s = ts % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}"


def inspect_bag(bag_path, topic_filter=None, top_n=None):
    if topic_filter:
        try:
            re.compile(topic_filter)
        except re.error as e:
            print(f"Error: invalid --topic-filter regex '{topic_filter}': {e}")
            return

    try:
        bag = rosbag.Bag(bag_path)
    except IOError:
        print(f"Error: bag file not found: {bag_path}")
        return

    with bag:
        info = bag.get_type_and_topic_info()

        # Time range
        start = bag.get_start_time()
        end = bag.get_end_time()
        duration = end - start

        print("=" * 100)
        print(f"BAG: {bag_path}")
        print(f"Duration: {duration:.2f}s  ({ts_to_str(start)} -> {ts_to_str(end)})")
        print(f"Total messages: {sum(t.message_count for t in info.topics.values())}")
        print("=" * 100)

        # Build topic list
        topics = []
        for topic_name, topic_info in sorted(info.topics.items()):
            if topic_filter and not re.search(topic_filter, topic_name):
                continue
            freq = topic_info.message_count / duration if duration > 0 else 0
            topics.append((topic_name, topic_info.msg_type, topic_info.message_count, freq))

        # Sort by message count descending
        topics.sort(key=lambda x: -x[2])
        if top_n:
            topics = topics[:top_n]

        print(f"\n{'Topic':<60s} {'Type':<45s} {'Count':>8s} {'Hz':>8s}")
        print("-" * 125)
        for name, msg_type, count, freq in topics:
            print(f"{name:<60s} {msg_type:<45s} {count:>8d} {freq:>8.1f}")

        print(f"\nTotal topics shown: {len(topics)}")


def main():
    parser = argparse.ArgumentParser(description="Inspect a rosbag file")
    parser.add_argument("bag", help="Path to .bag file")
    parser.add_argument("--topic-filter", help="Regex to filter topic names", default=None)
    parser.add_argument("--top", type=int, help="Show only top N topics by message count", default=None)
    args = parser.parse_args()
    inspect_bag(args.bag, args.topic_filter, args.top)


if __name__ == "__main__":
    main()
