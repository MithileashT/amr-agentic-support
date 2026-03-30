# Rosbag Analysis Guide

Pure Python rosbag reader. No ROS install needed.

## Setup

```bash
pip install rosbags
```

## Python Template

```python
from rosbags.rosbag1 import Reader
from rosbags.typesys import Stores, get_typestore
import datetime

typestore = get_typestore(Stores.ROS1_NOETIC)

with Reader('<bag_path>') as reader:
    # Register custom OKS message types from the bag
    for conn in reader.connections:
        if conn.msgdef:
            try:
                typestore.register_msgdef(conn.msgtype, conn.msgdef)
            except Exception:
                pass

    # List topics
    for topic, info in sorted(reader.topics.items()):
        print(f'{topic}  {info.msgcount} msgs  {info.msgtype}')

    # Time-filtered reading
    anchor = int(datetime.datetime.fromisoformat('<ISO_TIME>').timestamp() * 1e9)
    window = 120 * int(1e9)  # 2 minutes in nanoseconds

    conns = [c for c in reader.connections if c.topic == '/rosout']
    for conn, timestamp, rawdata in reader.messages(connections=conns):
        if anchor - window <= timestamp <= anchor + window:
            msg = typestore.deserialize_ros1(rawdata, conn.msgtype)
            if msg.level >= 8:  # ERROR/FATAL
                ts = timestamp / 1e9
                print(f'[{ts:.3f}] [{msg.name}] {msg.msg}')
```

## Topic Reference

### Robot bags (`robot<N>_*.bag`)

| Topic | What it tells you |
|---|---|
| `/rosout` | **Start here.** Unified log stream from all ROS nodes. Filter `msg.level >= 8` for ERROR/FATAL. Fields: `msg.name` (node), `msg.msg` (text), `msg.level` (DEBUG=1, INFO=2, WARN=4, ERROR=8, FATAL=16). |
| `/robot<N>/estimated_state` | Navigation estimator state — position, velocity, covariance, status. |
| `/robot<N>/odom` | Raw odometry — velocity anomalies, sudden drops (slip). |
| `/robot<N>/navigate/result` | Navigation action results — result code (e.g., ESTIMATED_STATE_NOT_FINITE). |
| `/robot<N>/navigate/feedback` | In-flight navigation feedback. |
| `/robot<N>/base_controller_diagnostics` | Hardware diagnostics — motors, sensors. |
| `/robot<N>/sensorbars` | IR sensorbar readings — line-following localization. |
| `/robot<N>/sensorbars_status` | Sensorbar hardware status — firmware-reported thresholds (black_threshold, white_threshold, brightness), EEPROM state, error_after_init flags. Compare thresholds across bars to detect outliers. Note: hardware register thresholds differ from ROS calibration thresholds. |
| `/robot<N>/power_monitor` | Battery/power state. |
| `/robot<N>/imu` | IMU data — sudden spikes. |
| `/agent_status` | LBC agent status — mode, task state, errors. |

### Edge bags (`server_*.bag`)

| Topic | What it tells you |
|---|---|
| `/rosout_agg` | **Start here.** Aggregated log stream from all edge nodes — fleet-wide application logs. |
| `/global_errors` | Error status for all robots. When errors were raised/cleared. |
| `/agent_status` | Fleet-wide agent statuses. |
| `/diagnostics` | System diagnostics. |
| `/oks_edge_broadcaster/statuses` | All robot statuses broadcast from edge. |

## Analysis Workflow

1. **List topics**: Note robot name, time range. Confirm bag covers anchor time.
2. **Extract errors (tight window)**: `/rosout` for `level >= 8` within +/- 2 min of anchor.
3. **Expand if needed**: Widen to +/- 10 min, look at preceding WARN messages.
4. **Discontinuity & dropout detection** (MANDATORY — run on all key topics):
   Scan for gaps, frequency drops, and sudden message cessation. See "Discontinuity Detection" section below.
5. **Inspect specific topics**: Based on error found, read relevant data topic in same time window.
6. **Check estimator position**: For sensorbar/navigation errors, read `/robot<N>/estimated_state` and check for floor-level discontinuities (z-value jumps > 0.5). A position jump while the robot is physically stationary indicates catastrophic estimator corruption from bad sensorbar input.

## Discontinuity Detection

**Why this matters:** Hardware failures, container crashes, and sensor degradation often manifest as messages suddenly stopping or frequency dropping — NOT as explicit error messages. Irfan's 97442 diagnosis ("rear sensor bar did not detect the white line") was invisible in `/rosout` errors but would show as `/robot<N>/sensorbars` messages ceasing or frequency dropping from the expected rate.

### Python Template — Topic Frequency & Gap Detector

```python
from rosbags.rosbag1 import Reader
from collections import defaultdict
import datetime

def detect_discontinuities(bag_path, topics=None, gap_threshold_s=2.0, freq_drop_pct=50):
    """Detect message gaps, frequency drops, and sudden cessation in rosbag topics.

    Args:
        bag_path: Path to .bag file
        topics: List of topics to check (None = all topics with >10 msgs)
        gap_threshold_s: Flag gaps larger than this (seconds)
        freq_drop_pct: Flag when frequency drops by this percentage
    """
    findings = []

    with Reader(bag_path) as reader:
        # Default: check all topics with meaningful message counts
        if topics is None:
            topics = [t for t, info in reader.topics.items() if info.msgcount > 10]

        for topic in topics:
            conns = [c for c in reader.connections if c.topic == topic]
            if not conns:
                continue

            timestamps = []
            for conn, timestamp, rawdata in reader.messages(connections=conns):
                timestamps.append(timestamp / 1e9)  # Convert to seconds

            if len(timestamps) < 2:
                continue

            # 1. Detect GAPS — periods where no messages arrive
            for i in range(1, len(timestamps)):
                gap = timestamps[i] - timestamps[i-1]
                if gap > gap_threshold_s:
                    findings.append({
                        'type': 'GAP',
                        'topic': topic,
                        'start': timestamps[i-1],
                        'end': timestamps[i],
                        'duration_s': round(gap, 2),
                        'detail': f'{gap:.1f}s gap (threshold: {gap_threshold_s}s)'
                    })

            # 2. Detect FREQUENCY DROPS — sliding window comparison
            window_s = 5.0  # 5-second windows
            buckets = defaultdict(int)
            for ts in timestamps:
                bucket = int(ts / window_s)
                buckets[bucket] += 1

            sorted_buckets = sorted(buckets.items())
            for i in range(1, len(sorted_buckets)):
                prev_count = sorted_buckets[i-1][1]
                curr_count = sorted_buckets[i][1]
                if prev_count > 0 and curr_count < prev_count * (1 - freq_drop_pct/100):
                    bucket_time = sorted_buckets[i][0] * window_s
                    findings.append({
                        'type': 'FREQ_DROP',
                        'topic': topic,
                        'time': bucket_time,
                        'from_count': prev_count,
                        'to_count': curr_count,
                        'detail': f'{prev_count}→{curr_count} msgs/window at t={bucket_time:.1f}s'
                    })

            # 3. Detect EARLY CESSATION — topic stops before bag ends
            bag_end = max(ts for t in reader.topics.values()
                        for ts in [t.msgcount])  # approximation
            last_msg = timestamps[-1]
            first_msg = timestamps[0]
            bag_duration = timestamps[-1] - timestamps[0] if len(timestamps) > 1 else 0

            # Check if this topic stops significantly before other topics
            all_last_times = []
            for t in topics:
                t_conns = [c for c in reader.connections if c.topic == t]
                for conn, timestamp, rawdata in reader.messages(connections=t_conns):
                    pass  # iterate to last
                if timestamp:
                    all_last_times.append(timestamp / 1e9)

            if all_last_times:
                global_last = max(all_last_times)
                if global_last - last_msg > gap_threshold_s * 5:
                    findings.append({
                        'type': 'EARLY_STOP',
                        'topic': topic,
                        'last_msg_time': last_msg,
                        'bag_continues_until': global_last,
                        'detail': f'Topic stopped {global_last - last_msg:.1f}s before bag end'
                    })

    return findings
```

### Key Topics to Check for Discontinuities

| Topic | Normal rate | What a gap means |
|---|---|---|
| `/robot<N>/sensorbars` | ~20-50 Hz | Sensor bar hardware failure or disconnect — robot loses line-following |
| `/robot<N>/odom` | ~50 Hz | Motor controller disconnect or power loss |
| `/robot<N>/estimated_state` | ~20 Hz | Estimator crash or input starvation |
| `/robot<N>/power_monitor` | ~1 Hz | Battery monitoring lost — imminent power event |
| `/robot<N>/imu` | ~100 Hz | IMU disconnect — navigation dead reckoning fails |
| `/robot<N>/base_controller_diagnostics` | ~1 Hz | Hardware diagnostics lost |
| `/rosout` | varies | Container crash or node death |

### What to Report

For each finding, report:
- **GAP**: "Topic X had a {N}s gap at {timestamp} — expected continuous at {rate}Hz"
- **FREQ_DROP**: "Topic X frequency dropped from {N} to {M} msgs/5s at {timestamp}"
- **EARLY_STOP**: "Topic X stopped {N}s before bag end — other topics continued"

Cross-reference with Loki timeline: if a sensorbar topic drops at the same time Loki shows `cmd_vel_navigation` drops, that's the sensor bar causing the navigation failure, not congestion.

## Notes

- `.bag.active` files are truncated bags — `rosbags` handles them gracefully.
- Bags are LZ4 compressed — decompressed transparently.
- Message fields accessed as Python attributes (e.g., `msg.pose.pose.position.x`).
- Container restarts visible as **md5sum/datatype mismatch** errors on topic subscriptions (e.g., `NavigateActionGoal`) — a restarted node re-subscribes with a potentially different message definition hash. Also visible as odometry timestamp lookup failures (`Interpolated odometry lookup FAILED`) immediately after restart.
