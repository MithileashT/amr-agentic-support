# Steps 6 + 6b: State Transitions & Zoom-In

> **Previous:** [Step 5](step5_cross_correlate.md) | **Next:** [Step 7](step7_code_trace.md)

## 6. Detect State Transitions

```bash
python3 scripts/state_transitions.py <bag> \
    --topic /robot/estimated_state --field status \
    --window 04:49:28 04:49:40 \
    --mode discrete \
    --context-fields pose.pose.position.y twist.twist.linear.y
```

Modes:
- `discrete` — reports every value change (e.g. status 0→4)
- `threshold` — reports crossings of `--threshold` value (e.g. velocity crossing 0)

Context fields are printed alongside each transition for correlation.

### Step 6 Reasoning Requirements

**Before running, reason about which transitions matter:**

```
PRE-STEP REASONING — Step 6: State Transitions

Field to track: [field] — tracking this because [reason tied to hypothesis]
Mode: [discrete/threshold] — chosen because [discrete for enum states; threshold for continuous values crossing a critical limit]
Context fields: [list] — these reveal what was happening physically when the state changed
  Example: tracking 'status' transitions with context 'twist.twist.linear.y' shows the velocity AT THE MOMENT the slip detector fired — this reveals whether the velocity was actually abnormal

Expected transitions:
  If Ha: expect status 0→SLIPPED when estimated velocity was [abnormally low] but odom was [normal]
  If Hb: expect status 0→SLIPPED when BOTH estimated and odom showed [low velocity]
```

**After running, output checkpoint:**

```
REASONING CHECKPOINT — Step 6: State Transitions

Transitions found:
  [timestamp]: [field] [old]→[new], context: [field1]=[val1], [field2]=[val2]
  [timestamp]: [field] [old]→[new], context: [field1]=[val1], [field2]=[val2]

Causal chain ordering:
  [Which transition came first? Second? Third?]
  [Do the context field values at each transition tell a consistent story?]
  [Example: if velocity was 0.4 at SLIPPED transition but odom context shows 0.99, 
   this proves the slip was declared based on false estimator data, not real wheel slip]

Hypothesis update:
  Ha: [context values at transition prove/disprove Ha — cite exact values]
  Hb: [context values at transition prove/disprove Hb — cite exact values]
Time between transitions: [if multiple transitions, the gap between them reveals the cascade speed]
Next step: [typically zoom-in to get full-resolution view of what happened between transitions]
```

## 6b. Zoom-in & Diagnostic Topics

After Steps 3–6 reveal the anomaly window, **zoom in** and **check diagnostic topics**.

### Progressive Zoom-In

Rarely is the first pass sufficient. Follow this pattern:

1. **Wide pass** — cross_correlate at 100–200ms buckets over ±10s around the incident → identifies which second(s) matter
2. **Narrow pass** — timeline_extract at full rate (sample-rate 1) over the 1–2 second anomaly window → individual messages
3. **Surgical pass** — grep the output file at 10–50ms granularity → exact onset timestamp

Example zoom sequence from a real investigation:
```bash
# Pass 1: 100ms buckets, 10s window → anomaly at 05:45:03.300
python3 scripts/cross_correlate.py <bag> --window 05:44:58 05:45:08 --bucket-ms 100 ...

# Pass 2: every message, 2s window → first divergence visible
python3 scripts/timeline_extract.py <bag> --window 05:45:02 05:45:04 --sample-rate 1 ...

# Pass 3: grep for the exact 200ms onset
grep "05:45:03\.[2-5]" /tmp/rca_timeline.txt
```

### Diagnostic / Internal Topics

Many ROS systems publish **internal diagnostic topics** that reveal why decisions were made. These are goldmines for RCA but are easy to overlook.

**How to find them:** After `bag_inspect`, look for topics with names containing:
- `debug`, `diagnostics`, `internal`, `measurement_updates`, `rejected`, `status`
- Topics that seem like internal state rather than sensor data or commands

**Example:** `/robot/pose_measurement_updates` has a `rejected` field showing when the Mahalanobis distance check rejected a measurement — this directly revealed why the estimator diverged:

```bash
# Discover the message structure
python3 scripts/msg_inspect.py <bag> --topic /robot/pose_measurement_updates

# Track rejections with context
python3 scripts/state_transitions.py <bag> \
    --topic /robot/pose_measurement_updates --field rejected \
    --window 04:49:28 04:49:40 --mode discrete \
    --context-fields y_min y_max pre_update.pose.pose.position.y
```

**Always `msg_inspect` at least 2–3 diagnostic topics** after the broad `bag_inspect`. They often contain the "why" that sensor data alone cannot explain.

### Step 6b Reasoning Requirements

**Before zooming in, justify the zoom:**

```
PRE-STEP REASONING — Step 6b: Zoom-In

Why zooming is warranted: [the mechanism is still unclear at current resolution / need to resolve temporal ordering / need per-message values for the causal chain]
Current resolution: [100ms buckets / 10Hz sample rate / etc.]
Target resolution: [50ms buckets / per-message / etc.]
What I'm looking for: [exact onset timestamp / per-message covariance evolution / measurement rejection sequence]
Which hypothesis this resolves: [at current resolution, Ha and Hb both explain the data — higher resolution should show which component diverged first]
```

**After zooming, output checkpoint:**

```
REASONING CHECKPOINT — Step 6b: Zoom-In

New temporal resolution: [e.g., per-message at 100Hz = 10ms resolution]
Key findings at higher resolution:
  [timestamp.xxx]: [field]=[value] — FIRST deviation from baseline
  [timestamp.xxx]: [field]=[value] — cascade continues
  [timestamp.xxx]: [field]=[value] — failure state reached
Temporal ordering NOW resolved:
  [Component A] diverged at [time1]
  [Component B] diverged at [time2] — [delta]ms LATER
  → A caused B (not vice versa)

Diagnostic topic findings:
  [topic]: [what internal state was revealed — e.g., rejected=true at [time], showing measurement was rejected]
  How this connects: [why the internal state explains the external symptom]

Mechanism identified: [YES — describe the full mechanism / NO — describe what's still unclear]
If YES → proceed to Step 7 (source code tracing) to find the exact code
If NO → [what additional data or analysis is needed]

Hypothesis FINAL status after zoom-in:
  Ha: [SUPPORTED/ELIMINATED — with specific per-message evidence]
  Hb: [SUPPORTED/ELIMINATED — with specific per-message evidence]
```

**When to STOP zooming:** Zoom until you can answer "what caused what" with per-message evidence. If 50ms buckets resolve the temporal ordering, don't zoom to 10ms — diminishing returns waste context. The goal is a mechanistic explanation, not maximum resolution.
