#!/usr/bin/env python3
"""Inspect message structure of a topic — show field names, types, and a sample.

Usage:
    python3 msg_inspect.py <bag_path> --topic TOPIC [--sample-count N]

Examples:
    python3 msg_inspect.py robot.bag --topic /robot24/estimated_state
    python3 msg_inspect.py robot.bag --topic /robot24/sensorbars --sample-count 3
"""
import argparse

import rosbag


def inspect_msg(bag_path, topic, sample_count=1):
    try:
        bag = rosbag.Bag(bag_path)
    except Exception as e:
        print(f"Error opening bag file '{bag_path}': {e}")
        return

    with bag:
        print(f"\n{'=' * 90}")
        print(f"MESSAGE STRUCTURE: {topic}")
        print(f"{'=' * 90}")

        count = 0
        for _, msg, t in bag.read_messages(topics=[topic]):
            if count == 0:
                msg_type = type(msg).__module__ + "." + type(msg).__name__
                print(f"Type: {msg_type}")
                print(f"\nField tree:")
                _print_fields(msg, indent=2, max_depth=5)

                # Show constants if any
                constants = {k: v for k, v in vars(type(msg)).items()
                             if k.isupper() and isinstance(v, (int, float, str))}
                if constants:
                    print(f"\nConstants:")
                    for k, v in sorted(constants.items()):
                        print(f"  {k} = {v}")

            ts = t.to_sec()
            h = int(ts // 3600) % 24
            m = int(ts % 3600) // 60
            s = ts % 60
            print(f"\n--- Sample {count + 1} at {h:02d}:{m:02d}:{s:06.3f} ---")
            print(str(msg)[:2000])  # truncate very long messages

            count += 1
            if count >= sample_count:
                break

        if count == 0:
            print("  No messages found for this topic")


def _print_fields(msg, indent=0, max_depth=5, prefix=""):
    if max_depth <= 0:
        return
    for slot in getattr(msg, "__slots__", []):
        val = getattr(msg, slot)
        full_path = slot if not prefix else f"{prefix}.{slot}"
        type_name = type(val).__name__
        path_hint = f"  \u2192 {full_path}"

        if isinstance(val, (int, float, bool, str)):
            print(f"{' ' * indent}{slot}: {type_name} = {val}{path_hint}")
        elif isinstance(val, (list, tuple)):
            if len(val) == 0:
                print(f"{' ' * indent}{slot}: {type_name}[] (empty){path_hint}")
            elif isinstance(val[0], (int, float, bool, str)):
                print(f"{' ' * indent}{slot}: {type_name}[{len(val)}] of {type(val[0]).__name__}{path_hint}")
            elif hasattr(val[0], "__slots__"):
                print(f"{' ' * indent}{slot}: {type_name}[{len(val)}] of {type(val[0]).__name__}:{path_hint}")
                _print_fields(val[0], indent + 4, max_depth - 1, full_path + "[0]")
            else:
                print(f"{' ' * indent}{slot}: {type_name}[{len(val)}]{path_hint}")
        elif hasattr(val, "__slots__"):
            print(f"{' ' * indent}{slot}: {type_name}{path_hint}")
            _print_fields(val, indent + 4, max_depth - 1, full_path)
        else:
            print(f"{' ' * indent}{slot}: {type_name}{path_hint}")


def main():
    parser = argparse.ArgumentParser(description="Inspect message structure of a rosbag topic")
    parser.add_argument("bag", help="Path to .bag file")
    parser.add_argument("--topic", required=True, help="Topic name")
    parser.add_argument("--sample-count", type=int, default=1, help="Number of sample messages to show")
    args = parser.parse_args()
    inspect_msg(args.bag, args.topic, args.sample_count)


if __name__ == "__main__":
    main()
