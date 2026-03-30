# Step 5: Cross-Correlate Topics

> **Previous:** [Step 4](step4_timeline.md) | **Next:** [Step 6](step6_transitions_zoom.md)

```bash
python3 scripts/cross_correlate.py <bag> \
    --window 04:49:34 04:49:38 --bucket-ms 100 \
    --topic-fields "/robot/estimated_state:twist.twist.linear.y" \
                   "/robot/odom:twist.twist.linear.y" \
                   "/robot/cmd_vel:linear.y"
```

Divides window into fixed-width buckets. Shows count/mean/min/max per topic-field in each bucket. Use `count` as field name to just count messages. Reveals divergence between topics.

### Step 5 Reasoning Requirements

**Cross-correlation is the critical hypothesis test.** This is where you compare what different components "saw" at the same moment — the divergence point identifies the faulty component. **Invest the most reasoning effort here.**

**Before running, write explicit predictions for each topic-field pair:**

```
PRE-STEP REASONING — Step 5: Cross-Correlate

Topic-fields selected:
  /robot/estimated_state:twist.twist.linear.y — estimator's belief about velocity
  /robot/odom:twist.twist.linear.y — wheel encoder measurement (ground truth for wheel speed)
  /robot/cmd_vel:linear.y — controller's commanded velocity

Divergence predictions per hypothesis:
  If Ha (estimator overcorrection):
    → estimated_state diverges FROM odom (est drops while odom stays steady)
    → cmd_vel FOLLOWS estimated_state (controller trusts the estimator)
    → odom eventually drops too (because controller reduced real velocity)
    → KEY: estimated drops FIRST, odom drops LATER — temporal ordering proves causality

  If Hb (physical slip):
    → odom drops FIRST (wheels physically slipped)
    → estimated_state drops AFTER (estimator correctly tracks the slip)
    → cmd_vel may increase (controller tries to compensate)
    → KEY: odom drops FIRST, estimated follows — opposite ordering from Ha

  If Hc (sensor dropout):
    → Topic goes to 0 count or missing buckets (already eliminated by Step 3 if clean)

  If Hd (controller stale data):
    → cmd_vel shows step changes that DON'T align with estimated_state changes
    → Lag visible between estimated_state change and cmd_vel response

Bucket size: [100ms for first pass — why: balances temporal resolution with readability. 
  If incident is <500ms, use 50ms. If >5s, use 200ms.]
Window: [start]–[end] — [chosen because timeline_extract showed anomaly onset at X]
```

**After running, output checkpoint:**

```
REASONING CHECKPOINT — Step 5: Cross-Correlate

Divergence detected: [YES/NO]
Divergence point: bucket [timestamp] — [topic A] shows [value] while [topic B] shows [value]
Temporal ordering: [which topic diverged FIRST?]
  [topic1] changed at [time1], [topic2] changed at [time2]
  → [topic1] led by [delta]ms → the cause is in [component that produces topic1]

Prediction match:
  Ha predicted: est drops before odom → actual: [match/mismatch — cite bucket values]
  Hb predicted: odom drops before est → actual: [match/mismatch — cite bucket values]

Component boundary analysis:
  Sensor → Estimator boundary: [est tracks odom? / est diverges from odom?]
  Estimator → Controller boundary: [cmd_vel follows est? / cmd_vel independent?]
  Controller → Actuator boundary: [odom follows cmd_vel? / odom diverges?]
  → Divergence at [X→Y boundary] → root cause is in [component Y]

Hypothesis update:
  Ha: [SUPPORTED/ELIMINATED] — [cite specific bucket values proving the ordering]
  Hb: [SUPPORTED/ELIMINATED] — [cite specific bucket values]
Magnitude: [how large was the divergence? This indicates severity]
Next step: [typically zoom-in (Step 6b) to get per-message resolution at the divergence point]
```

### Critical Reasoning Rules for Cross-Correlation

1. **Temporal ordering is everything.** If A diverges before B, the cause is upstream of A (or in A itself). Don't just note that values differ — note WHICH changed first.
2. **Look at ALL three components together.** Sensor, estimator, controller. A two-way comparison can mislead; three-way reveals the full chain.
3. **Bucket boundaries can hide the onset.** If your divergence appears to start at the same bucket for two topics, NARROW the bucket size (Step 6b) to resolve the temporal ordering.
4. **Magnitude matters for severity assessment.** A 0.1 m/s divergence is a nuisance; a 1.0 m/s divergence is catastrophic — note this for the RCA report.
5. **Scan for precursors in the WIDER window.** After finding the fatal divergence, go BACK 5–10 seconds and look for transient anomalies that self-recovered. "Near-miss" events that the system survived can reveal that it was operating at the edge before the catastrophic failure. If found, these precursors dramatically strengthen the algorithmic hypothesis (the system was repeatedly vulnerable) and weaken physical/environmental hypotheses (a floor defect wouldn't cause transient-then-recover patterns). Always report precursors — they inform severity and fix urgency.
6. **Create a visual temporal divergence proof when ordering is the key causal argument.** If cross-correlation establishes that signal A diverged before signal B (e.g., estimator crashes while odom stays steady, then odom follows 100ms later), construct an ASCII timeline graph for the RCA report. This graph is the single most convincing evidence artifact — a reader can see the causal ordering at a glance without parsing tables. See [step9_report.md](step9_report.md) section 3.x for the exact template.
