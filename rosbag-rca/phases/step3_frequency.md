# Step 3: Check Frequency Health

> **Previous:** [Step 2](step2_structure.md) | **Next:** [Step 4](step4_timeline.md)

```bash
python3 scripts/frequency_check.py <bag> --topics /robot/odom /robot/sensorbars --window HH:MM:SS HH:MM:SS
```

Reports mean/std/percentile dt, gap count above threshold. Use `--gap-threshold` to tune (default 50ms). Confirms whether a topic was publishing steadily or had dropouts.

### Step 3 Reasoning Requirements

**Before running, state predictions per hypothesis:**

```
PRE-STEP REASONING — Step 3: Frequency Check

Topics to check: [list] — each mapped to a hypothesis
Predictions:
  If Ha (estimator overcorrection) → expect NORMAL frequencies (100Hz, 0 gaps) — the problem is in the algorithm, not the data supply
  If Hb (physical slip) → expect NORMAL frequencies — physical events don't cause frequency drops
  If Hc (sensor dropout) → expect GAPS in [topic] — this is the defining signature of Hc
Decision criteria:
  Normal frequencies on all topics → ELIMINATES Hc (sensor dropout)
  Gaps >50ms in [topic] → SUPPORTS Hc, and identifies WHICH sensor dropped
  Gaps in multiple topics simultaneously → suggests system-level issue (CPU overload, bag recording problem)
```

**After running, output checkpoint:**

```
REASONING CHECKPOINT — Step 3: Frequency Check

Results: [topic] at [mean]Hz, std [X]ms, [N] gaps >50ms, max gap [Y]ms
Expected vs. Actual:
  Ha predicted normal → actual was [normal/anomalous] → [match]
  Hc predicted gaps → actual was [0 gaps/N gaps] → [match/mismatch]
Hypothesis update:
  Hc: [ELIMINATED — 0 gaps >50ms, perfect 100Hz | SUPPORTED — N gaps found in [topic]]
  [other hypotheses unchanged if frequencies normal]
Surprise: [any unexpected frequency behavior — e.g., topic at 50Hz instead of expected 100Hz]
Confidence: [assessment]
Next step: [what and why]
```

**Why frequency check is a powerful eliminator:** Sensor dropout (Hc-type hypotheses) is one of the most common suspected causes. A clean frequency check eliminates it in one step with high confidence — you can never get a false negative (if the sensor dropped out, frequency_check WILL show it). Run this early to clear the decks.

**Distinguish sensor gaps from output gaps.** After reviewing results, classify each gap:
- **Sensor/input topics** (e.g., odom, imu, sensorbars, lidar): gaps here are *potentially causal* — if the sensor stopped publishing, the estimator had no data.
- **Output/processing topics** (e.g., estimated_state, cmd_vel): gaps here are *symptomatic* — the processing node stalled because of something upstream (CPU overload, algorithmic hang, error handling). A 50ms gap in `estimated_state` during the exact crash window means the estimator was struggling, NOT that it caused the crash.

Don't let a gap on an output topic fool you into a sensor-dropout hypothesis. Always ask: "Is this topic an INPUT to the failing component, or an OUTPUT?" Only input gaps can be causal.
