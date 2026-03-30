# Syntax Reference

Quick reference for field paths, anomaly expressions, and time windows used across all rosbag-rca scripts.

## Field Path Syntax

All scripts share the same field resolution:

| Syntax | Example | Meaning |
|--------|---------|---------|
| `field` | `status` | Top-level attribute |
| `a.b.c` | `twist.twist.linear.y` | Nested attribute chain |
| `a[i]` | `pose_covariance[1]` | Array/tuple index |
| `a.b[i].c` | `bars[0].values[3]` | Mixed nesting |

Use `msg_inspect.py` to discover available fields before writing paths.

## Anomaly Expression Syntax

Used by `timeline_extract.py --anomaly`:

```
"field.path OP value"
```

Operators: `!=`, `==`, `<`, `>`, `<=`, `>=`. Value is parsed as float. Field path uses the same dot/bracket notation.

## Time Window Format

All `--window` arguments take `HH:MM:SS` or `HH:MM:SS.mmm` in **UTC** (matching rosbag internal timestamps). Scripts convert bag timestamps to time-of-day for matching.
