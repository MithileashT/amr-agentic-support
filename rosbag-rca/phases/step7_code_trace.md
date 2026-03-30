# Step 7: Source Code Tracing

> **Previous:** [Step 6b](step6_transitions_zoom.md) | **Next:** [Step 8](step8_resolution.md) | **Conditional:** [Step 7b — HAL/Firmware](step7b_hal_firmware.md)

Once bag data analysis identifies the faulty behavior (Steps 3–6b), **trace it to the exact source code**. This is not optional — the RCA rubric requires code traceability (criterion 2), and understanding the code transforms a "what happened" into a "why it happened."

> **When to branch to Step 7b:** If your code trace reaches the base controller boundary — odom values already wrong when published, cmd_vel not reaching wheels, sensor data coming from firmware is suspect — load [step7b_hal_firmware.md](step7b_hal_firmware.md) for the HAL/firmware deep-dive. Check `base_controller_diagnostics` topic first, identify robot version (v3.0 = CAN bus, v3.1 = SPI to STM32), then trace accordingly.

## When to Trace

- After you know **which node/component** misbehaved (e.g., the estimator diverged, the controller sent wrong cmd_vel, a measurement was rejected)
- You have a **specific behavior to explain** (e.g., "why did covariance become INF?", "why was the measurement rejected?", "what threshold was exceeded?")

## How to Trace

Use workspace search tools to find the relevant source code. **Always trace BACKWARD from the symptom** (see [systematic-debugging/references/root-cause-tracing.md](~/.copilot/skills/systematic-debugging/references/root-cause-tracing.md) for the general backward-tracing methodology):

1. **Start from the symptom** — search for the error code, status value, or topic name:
   ```
   Search: "ESTIMATED_STATE_NOT_FINITE" or "status = 4" or "covariance" + "inf"
   ```

2. **Follow the call chain upstream** — from the symptom to the cause:
   ```
   isFinite() check fails → who sets covariance to INF?
   → slip detector sets it → what triggers slip detection?
   → odom velocity drop exceeds threshold → why did velocity drop?
   → controller reduced cmd_vel → why?
   → estimated_state showed false velocity → VelocityEstimator Kalman update
   ```

3. **Read the critical code sections** — at each step, read the actual implementation:
   - Identify the exact condition/threshold being checked
   - Note parameter values (are they configurable? hardcoded?)
   - Check for known edge cases, missing guards, or overcorrections

4. **Document the code chain** — record file paths and line numbers:
   ```
   Code chain:
   1. movement_state.cpp L145: isFinite() → ESTIMATED_STATE_NOT_FINITE
   2. estimator.cpp L311-313: slip detector sets covariance = INF
   3. estimator.cpp L306: slip condition: current_odom + max_decrease < max_odom
   4. estimator_velocity.cpp L107: K1 * y overcorrection (ROOT CAUSE)
   ```

## What to Look For

| Pattern | Example | Why It Matters |
|---------|---------|----------------|
| **Unbounded updates** | `velocity += K * innovation` with no clamp | Large innovation causes overcorrection |
| **Threshold checks** | `if (mahalanobis_dist > 4)` reject | Explains why measurements were rejected |
| **State machines** | `status = STATUS_SLIPPED` | Reveals the exact transition conditions |
| **Missing guards** | No check for `cmd_vel` reduction before slip detection | Feedback loop vulnerability |
| **Configurable params** | `max_velocity_decrease` from rosparam | Tuning opportunity vs. code fix |

## Feedback Loop Awareness

**Critical pattern to watch for:** In robotics, many failures involve circular causality:

```
Estimator diverges → Controller reacts → Robot physically changes
→ Sensor detects change → Detector fires on the physical change
(but the physical change was CAUSED by the controller reacting
to the estimator's error, not by an external event)
```

When you see a detector (slip, collision, fault) fire: **always check whether the triggering physical event was caused by the controller reacting to a prior software fault.** If the code doesn't distinguish "robot decelerated because controller commanded it" from "robot decelerated because wheels slipped," that's the bug.

## Step 7 Reasoning Checkpoint

**Before tracing code, state what you're looking for:**

```
PRE-STEP REASONING — Step 7: Source Code Tracing

Faulty component identified from bag data: [component name — e.g., "velocity estimator"]
Specific behavior to explain: [e.g., "covariance snapped to near-zero after sensorbar re-acquisition, causing Kalman gain amplification"]
Starting symptom for backward trace: [error code / status value / topic field to search for]
What the code must explain: [the specific mechanism — not just "it crashed" but "why did covariance go to zero when sensorbars re-acquired?"]
```

**After tracing, output checkpoint:**

```
REASONING CHECKPOINT — Step 7: Source Code Tracing

Code chain (symptom → root cause):
  1. [file:line]: [what this code does] — SYMPTOM
  2. [file:line]: [what this code does] — intermediate step
  3. [file:line]: [what this code does] — ROOT CAUSE

Root cause mechanism: [in one paragraph, explain the engineering mechanism — what the code does wrong and why it produces the observed bag data behavior]

Does the code explain ALL the bag data observations?
  [observation 1]: explained by [code:line] — YES/NO
  [observation 2]: explained by [code:line] — YES/NO
  [If any observation is NOT explained by the code, the trace is incomplete — dig deeper]

Missing guard / vulnerability: [what code change would prevent this — e.g., "no covariance floor after measurement update"]
Feedback loop present: [YES/NO — if YES, describe the loop and which code enables it]

Confidence that code trace explains the incident: [high/medium/low]
  If medium/low: [what's still unclear — need additional code reading? different component?]
```

**The code trace must explain the bag data.** If the code you found doesn't predict the exact values and timing you observed in the bag, either your code trace is wrong or there's an additional factor. Don't declare the code trace complete until it explains the specific observed values (not just the general failure mode).
