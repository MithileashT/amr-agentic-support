# Step 4: Extract Timeline with Anomaly Markers

> **Previous:** [Step 3](step3_frequency.md) | **Next:** [Step 5](step5_cross_correlate.md)

```bash
python3 scripts/timeline_extract.py <bag> \
    --topics /robot/estimated_state \
    --window 04:49:30 04:49:40 \
    --fields status twist.twist.linear.y pose_covariance[1] \
    --sample-rate 10 \
    --anomaly "status != 0" "twist.twist.linear.y < -0.1"
```

Extracts field values over time. `--sample-rate N` prints every Nth message but **always** prints anomaly matches. Field paths use dot notation; array indexing via `field[i]`.

### Step 4 Reasoning Requirements

**Before running, reason through field and anomaly selection:**

```
PRE-STEP REASONING — Step 4: Timeline Extract

Window selection: [start]–[end] — WHY this window? [based on rosout incident timing / bag_inspect range / previous step findings]
Topic + fields selected:
  [topic]:[field1] — tests Ha because [reason]
  [topic]:[field2] — tests Hb because [reason]
Anomaly expressions:
  "[field] [op] [value]" — this threshold chosen because [physical meaning / hypothesis prediction]
  Example: "twist.twist.linear.y < -0.1" — if velocity goes negative during forward travel, it indicates overcorrection (Ha)
Sample rate: [N] — chosen because [100Hz×10s = 1000 msgs at rate 1; rate 10 gives manageable 100 rows while anomalies still print]
```

**After running, output checkpoint:**

```
REASONING CHECKPOINT — Step 4: Timeline Extract

Anomalies found: [count] anomaly messages at timestamps [list key ones]
Normal behavior: [what the data looked like BEFORE the anomaly — this establishes the baseline]
Anomaly onset: [exact timestamp where values first deviate from baseline]
Anomaly pattern:
  [Describe the shape: sudden step? gradual drift? oscillation? single spike?]
  [This shape matters: a sudden step suggests discrete event (measurement update, state transition);
   gradual drift suggests accumulating error; oscillation suggests feedback instability]
Hypothesis update:
  Ha: [what this timeline shows for/against Ha — cite specific values]
  Hb: [what this timeline shows for/against Hb]
Causal ordering: [which field changed FIRST? This indicates the cause vs. effect]
Next step: [what to investigate further and why — typically cross_correlate to compare across topics]
```

**Key reasoning principle for Step 4:** The SHAPE and TIMING of anomalies carry causal information:
- **Sharp step** (value changes in 1-2 messages): discrete event caused it — look for a measurement update, state change, or external trigger at exactly that timestamp
- **Gradual drift** (value changes over 100+ ms): accumulating error — look for bias, integration error, or slowly degrading input
- **Oscillation**: feedback loop — the system is fighting itself (controller vs. estimator, or Kalman update vs. prediction)
- **Which field changes first**: establishes causality. If covariance drops 50ms before velocity crashes, the covariance change CAUSED the velocity crash (not vice versa)
