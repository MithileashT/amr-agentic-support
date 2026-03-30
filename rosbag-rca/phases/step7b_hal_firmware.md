# Step 7b: Base Controller & HAL/Firmware Deep-Dive

> **Previous:** [Step 7](step7_code_trace.md) | **Next:** [Step 8](step8_resolution.md)
> **Conditional phase** — load only when the investigation implicates the base controller, motor control, sensor data path, or communication link between Jetson and MCU.

## When to Load This Phase

- Step 7 code tracing reached the base controller boundary (e.g., odom values already wrong when published, cmd_vel not reaching wheels)
- Bag data shows: stale/missing odom, sensorbar dropouts, motor errors, SPI communication failures
- Diagnostics topic shows component errors or communication degradation
- There is a mismatch between commanded velocity and physical robot movement that is NOT explained by the estimator or navigation controller

## 7b.1: Check Base Controller Diagnostics

The base controller publishes a comprehensive diagnostics message. **Always check this first** — it reveals the health of every subsystem before you need to dig deeper.

### Find the topic

```bash
# In bag_inspect output, look for:
#   /robot/base_controller_diagnostics  (oks_robot_base_controller_msgs/Diagnostics)
# The topic name is configurable but defaults to "base_controller_diagnostics"
python3 scripts/bag_inspect.py <bag> | grep -i "base_controller\|diagnostics"
```

### Inspect the message structure

```bash
python3 scripts/msg_inspect.py <bag> --topic /robot/base_controller_diagnostics
```

### Key fields in `Diagnostics.msg`

```
state.state                      # Overall component state (0=DISABLED..10=OK..13=ERROR)
robot_version                    # "3.0.1" or "3.1.0" — CRITICAL for choosing investigation path
robot_model                      # Robot model string
drivetrain.state.state           # Motor controller health
drivetrain.comms_status          # 0=OK, 1=Degraded, 2=Failed
drivetrain.motor_error_count[]   # Per-motor error counts
drivetrain.motor_error_code[]    # Per-motor error codes
robot_datalink.state.state       # SPI link health (v3.1 only)
robot_datalink.comms_status      # 0=OK, 1=Degraded, 2=Failed
robot_datalink.spi_transceive_failure_count
robot_datalink.loop_rate_hz      # Should be ~400Hz
robot_datalink.firmware_version  # STM32 firmware version
imu.state.state                  # IMU health
imu.data_frequency_hz            # Should be ~100Hz
imu.spi_communication_errors     # v3.1: SPI errors to IMU
sensorbars[0..3].state.state     # Per-sensorbar health
sensorbars[0..3].comms_status    # Communication status per bar
can.state.state                  # CAN bus health (v3.0 only)
can.can_bus_off_cnt              # CAN bus-off events (critical)
sensor_manager.state.state       # Firmware-side sensor manager (v3.1)
```

### Extract diagnostics timeline

```bash
# Track component states over time
python3 scripts/timeline_extract.py <bag> \
    --topic /robot/base_controller_diagnostics \
    --fields state.state robot_version drivetrain.comms_status robot_datalink.comms_status \
    --window <start> <end> --sample-rate 1

# Track SPI error accumulation (v3.1)
python3 scripts/timeline_extract.py <bag> \
    --topic /robot/base_controller_diagnostics \
    --fields robot_datalink.spi_transceive_failure_count robot_datalink.loop_rate_hz \
             robot_datalink.comms_error_count \
    --window <start> <end> --sample-rate 1

# Track motor errors
python3 scripts/timeline_extract.py <bag> \
    --topic /robot/base_controller_diagnostics \
    --fields drivetrain.motor_error_count drivetrain.motor_error_code \
             drivetrain.comms_status drivetrain.recovery_phase \
    --window <start> <end> --sample-rate 1
```

### What to look for

| Observation | Meaning |
|---|---|
| `comms_status` jumps from 0→1→2 | Communication link degrading — dig into SPI (v3.1) or CAN (v3.0) |
| `spi_transceive_failure_count` increasing | SPI frame errors between Jetson and STM32 |
| `loop_rate_hz` drops below 350 | SPI comms loop falling behind — scheduling or bus contention |
| `schedule_missed_deadline` > 0 | Real-time deadline misses in the 400Hz comms loop |
| `motor_error_code` non-zero | Motor driver fault — hardware issue |
| `can_bus_off_cnt` > 0 | CAN bus went offline — wiring or noise issue (v3.0) |
| `imu.spi_communication_errors` > 0 | IMU SPI link degraded (v3.1) |
| Any `state.state` = 13 (ERROR) | That subsystem has a hard fault |

## 7b.2: Determine Robot Version

**The robot version determines the entire hardware communication path.** Read it from the diagnostics:

```bash
python3 scripts/msg_inspect.py <bag> --topic /robot/base_controller_diagnostics
# Look for: robot_version = "3.0.1" or "3.1.0"
```

Or extract from the first message:
```bash
python3 scripts/timeline_extract.py <bag> \
    --topic /robot/base_controller_diagnostics \
    --fields robot_version --sample-rate 1 | head -5
```

### Architecture Differences

```
┌─────────────────────────────────────────────────────────────────────┐
│  v3.0 (robot_version < 3.1)                                        │
│                                                                     │
│  Jetson ──[CAN bus]──► Motor Controllers (CANopen)                 │
│    │                    ├─ Motor front-right                        │
│    │                    ├─ Motor front-left                         │
│    │                    ├─ Motor rear-right                         │
│    │                    └─ Motor rear-left                          │
│    │                                                                │
│    ├──[I2C/SPI]──► Sensorbars (direct from Jetson)                 │
│    ├──[I2C]──────► IMU (direct from Jetson)                        │
│    └──[USB]──────► Distance sensors                                │
│                                                                     │
│  Code: rr_oks_robot_base_controller (workspace)                    │
│  Key files: base_controller_app.cpp, can_open.cpp                  │
│  Diagnostics: CAN bus errors, motor driver states                  │
│                                                                     │
├─────────────────────────────────────────────────────────────────────┤
│  v3.1 (robot_version >= 3.1)                                       │
│                                                                     │
│  Jetson ──[SPI @ 400Hz]──► STM32 Zephyr MCU                       │
│    (nanopb protobuf)        ├──► Motor controllers                 │
│    (CRC16-CCITT)            ├──► Sensorbars                        │
│    (256-byte frames)        ├──► IMU                               │
│                             └──► Distance sensors                  │
│                                                                     │
│  Jetson-side code: rr_oks_robot_base_controller (workspace)       │
│    Key file: robot_datalink.cpp — SPI transceive loop              │
│                                                                     │
│  Firmware code: oksbot_base_ctrl_fw (SEPARATE REPO)                │
│    https://github.com/rapyuta-robotics/oksbot_base_ctrl_fw         │
│    STM32 + Zephyr RTOS                                             │
│    Handles: motor control, sensor reading, packaging, CRC          │
│                                                                     │
│  Diagnostics: SPI errors, datalink loop rate, firmware errors      │
└─────────────────────────────────────────────────────────────────────┘
```

## 7b.3: Version-Specific Investigation

### v3.0 Path: CAN Bus & Motor Controllers

**Source code is entirely in the workspace.**

1. **CAN diagnostics** — check `can.can_bus_off_cnt`, `can_err_warning_cnt`, `can_err_passive_cnt`
2. **Motor status** — check `/robot/motor_status` topic for per-motor states
3. **Code trace into:**
   - `rr_oks_robot_base_controller/base_controller_app/src/base_controller_app.cpp` — main controller loop
   - CANopen communication: `can_open.h`, motor recovery logic
   - Motor status monitoring and error handling

```bash
# Useful searches in workspace:
grep -rn "ROBOT_VERSION_3_1\|registerJointStates\|oks_robot_canopen" \
    rr_oks_robot_base_controller/base_controller_app/src/
```

### v3.1 Path: SPI Datalink & STM32 Firmware

**Jetson-side code is in the workspace. Firmware code is in a separate repo.**

#### Jetson-side (workspace)

Trace into the SPI communication:

1. **`robot_datalink.cpp`** — the core SPI transceive loop (`commsLoop()`):
   - Runs at 400Hz in a dedicated thread
   - Builds nanopb `CmdVel` packet → serializes → SPI transceive → decodes response
   - Publishes odom, sensorbars, IMU, distance sensors from decoded firmware response
   - **Frame size:** 256 bytes, CRC16-CCITT checksum

2. **Key failure modes in the datalink:**

   | Failure | Where to Look | Impact |
   |---|---|---|
   | SPI transceive failure | `_link->transceivePacket()` returns ≤ 0 | No sensor data that cycle, odom stale |
   | CRC mismatch | `SerialDatalink` internal check | Packet dropped, possibly corrupt data |
   | Decode failure | `decodeRobotPacket()` | Sensor values missing or zero |
   | Stale detection | `_odom_stale`, `_sensorbar_stale` thresholds | Publishes stale warning |
   | Loop rate drop | `commsLoop` scheduling | Odom/sensor update rate degrades |
   | Missed deadline | `schedule_missed_deadline` counter | Real-time violation |

3. **Code search for SPI issues:**
   ```bash
   # Datalink communication path
   grep -n "transceivePacket\|decodeRobotPacket\|commsLoop\|STALE\|stale" \
       rr_oks_robot_base_controller/base_controller_app/src/robot_datalink.cpp

   # Error handling
   grep -n "ROS_ERROR\|ROS_WARN\|failure\|error" \
       rr_oks_robot_base_controller/base_controller_app/src/robot_datalink.cpp

   # nanopb message definitions (what goes over the wire)
   find rr_oks_robot_base_controller -name "*.proto" | xargs grep -l "Robot\|Odom\|Sensor"
   ```

#### Firmware-side (separate repo)

**Only dive into firmware when:**
- Jetson-side code looks correct but data coming FROM the firmware is wrong
- SPI communication is healthy (no CRC errors, no transceive failures) but sensor values are incorrect
- Diagnostics show firmware-specific errors (e.g., `sensor_manager` errors, IMU initialization failures)
- The STM32 firmware version in diagnostics is suspected to have a known bug

**Firmware repo:** https://github.com/rapyuta-robotics/oksbot_base_ctrl_fw
- STM32 + Zephyr RTOS
- Handles: motor control loop, sensor reading (sensorbars, IMU, distance sensors), nanopb packet encoding, CRC computation
- Communication: receives `CmdVel` from Jetson → sends back `RobotStatus` with all sensor data

**What to look for in firmware:**
- Motor control loop timing and PID tuning
- Sensor reading errors or initialization failures visible in `SensorManagerDiagnostics`
- nanopb encoding bugs that could corrupt field values
- Zephyr RTOS scheduling issues (thread priority, deadline misses)

**Clone and trace (only if needed):**
```bash
# Clone the firmware repo for code inspection
git clone https://github.com/rapyuta-robotics/oksbot_base_ctrl_fw /tmp/oksbot_fw
# Then use workspace search tools on /tmp/oksbot_fw
```

## 7b.4: Cross-Correlate Base Controller Data

Regardless of version, validate the data path end-to-end:

```bash
# Compare cmd_vel (input to base controller) vs odom (output from base controller)
python3 scripts/cross_correlate.py <bag> \
    --topic1 /robot/cmd_vel --field1 linear.x \
    --topic2 /robot/odom --field2 twist.twist.linear.x \
    --window <start> <end> --bucket-ms 100

# Compare sensorbar data from base_controller vs what estimator receives
# (are they the same? latency? dropped messages?)
python3 scripts/frequency_check.py <bag> \
    --topics /robot/sensorbars /robot/odom /robot/imu \
    --window <start> <end>
```

### End-to-End Data Path Validation

```
For v3.1, the full data path for sensor data:

Physical sensor → STM32 reads sensor → nanopb encode → SPI wire →
→ Jetson SPI receive → CRC check → nanopb decode → ROS publish →
→ Estimator subscribes → Kalman update

Failure can occur at ANY of these stages. The diagnostics topic
tells you which stage has errors. Cross-correlation tells you
where the data diverges from expected.
```

## Step 7b Reasoning Checkpoint

**Before diving into base controller, state what you're looking for:**

```
PRE-STEP REASONING — Step 7b: Base Controller / HAL

Why base controller is implicated: [specific bag data observation — e.g., "odom 
  values dropped to zero while cmd_vel was still being sent", or "sensorbar data 
  went stale 200ms before the estimator diverged"]
Robot version: [from diagnostics or rosout — determines investigation path]
Expected finding:
  If communication fault → diagnostics should show comms_status degradation and/or
    error counts increasing BEFORE the bag data anomaly
  If motor fault → drivetrain error codes should be non-zero around the anomaly time
  If firmware bug → Jetson-side data path looks clean but decoded values are wrong
```

**After investigation, output checkpoint:**

```
REASONING CHECKPOINT — Step 7b: Base Controller / HAL

Robot version: [3.0.x / 3.1.x]
Investigation path: [CAN bus / SPI datalink / firmware]

Diagnostics findings:
  Overall state: [OK / WARN / ERROR — at what time?]
  Communication: [comms_status values, error counts, when they changed]
  Specific subsystem: [which component showed issues — cite field=value@timestamp]

Cross-correlation with bag data:
  [Did the diagnostics anomaly precede, coincide with, or follow the bag data anomaly?]
  [If precede → base controller is the cause]
  [If follow → base controller is reacting to something upstream]

Root cause location:
  [Jetson-side code / SPI communication / STM32 firmware / hardware]
  [If firmware: need to examine oksbot_base_ctrl_fw repo — see firmware trace section]

Hypothesis update:
  [How does this evidence affect the active hypotheses?]

Next step:
  [If resolved → Step 8 for hypothesis resolution]
  [If firmware code trace needed → clone repo and trace]
  [If inconclusive → what additional data analysis is needed?]
```

## Quick Reference: ComponentState Values

| Value | Name | Meaning |
|---|---|---|
| 0 | DISABLED | Component disabled |
| 1 | NOT_INITIALIZED | Not yet initialized |
| 2 | INITIALIZING | Init in progress |
| 3 | INITIALIZATION_FAILED | Init failed |
| 4 | INITIALIZED | Init complete |
| 10 | OK | Healthy, operational |
| 11 | WARN | Operational with warnings |
| 12 | RECOVERING | Recovery in progress |
| 13 | ERROR | Hard fault |

## Proto Definitions (v3.1 SPI Wire Format)

The nanopb protobuf definitions define what goes over the SPI wire. Key proto file:

```
rr_oks_robot_base_controller/base_controller_app/libs/robot_base_controller_msgs/proto/
  robot_datalink_diagnostics.proto  — DataLinkDiagnosticsError enum + RobotDatalinkDiagnostics
```

Error flags in `DataLinkDiagnosticsError`:
```
ROBOT_DATALINK_SPI_TRANSCEIVE_FAILURE   = 0x01
ROBOT_DATALINK_VARINT_DECODE_FAILURE    = 0x02
ROBOT_DATALINK_PACKET_DECODE_FAILURE    = 0x04
ROBOT_DATALINK_ENCODE_FAILURE           = 0x08
ROBOT_DATALINK_CMD_VEL_PUBLISH_FAILURE  = 0x10
ROBOT_DATALINK_CRC_MISMATCH             = 0x20
ROBOT_DATALINK_LENGTH_MISMATCH          = 0x40
ROBOT_DATALINK_UNSUPPORTED_PAYLOAD      = 0x80
ROBOT_DATALINK_SCHEDULE_MISSED_DEADLINE = 0x100
```

These are bitflags in `robot_datalink.error_flags` — decode to identify specific SPI failure modes.
