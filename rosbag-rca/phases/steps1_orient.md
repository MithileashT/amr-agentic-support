# Steps 1 + 1b: Orient — Bag Contents & Rosout Narrative

> **Previous:** Phase 0 (hypotheses formulated) | **Next:** [Step 2](step2_structure.md) or [Step 3](step3_frequency.md)

## 1. Orient — What's in the bag?

```bash
python3 scripts/bag_inspect.py <bag> --top 20
```

Shows all topics, message types, message counts, frequencies, and time range. Use `--topic-filter` regex to narrow (e.g. `--topic-filter "robot24"`).

### Step 1 Reasoning Requirements

**Before running:** State which topics you NEED to find for your crucial experiments. For example: "To test Ha (Kalman overcorrection), I need `/robot/estimated_state` and `/robot/odom`. To test Hc (sensor dropout), I need `/robot/sensorbars`."

**After running, output this checkpoint:**

```
REASONING CHECKPOINT — Step 1: Orient

Topics found: [list key topics with frequencies]
Topics needed but MISSING: [any crucial experiment topics not in the bag]
Time coverage: bag covers [start]–[end], incident at [time] → [covered/not covered]
Frequency sanity: [topic] at [X] Hz (expected ~100Hz) → [normal/anomalous]
Hypothesis impact:
  [If any needed topic is missing, note which hypothesis becomes untestable]
  [If frequencies look anomalous, note which hypothesis this hints at]
Plan adjustment: [any changes to investigation plan based on what's available]
```

**Why this matters:** If the bag doesn't contain a topic needed for a crucial experiment, you must redesign that test NOW — not discover the gap 3 steps later. If a topic publishes at an unexpected frequency, that's already evidence.

## 1b. Rosout Narrative (LLM triage)

```bash
python3 scripts/rosout_extract.py <bag> --min-level WARN
```

Extracts `/rosout` and `/rosout_agg` messages — **human-readable text logs** published by every ROS node. These contain the node name, severity level, source file:line, and a free-text message describing what happened.

**Why this matters for RCA:** Rosout provides the narrative arc of an incident in plain text that the LLM can directly process. While numeric topics (estimated_state, odom, covariance) are essential for engineering analysis, rosout tells you *what the software thought was happening* — error messages, state transitions, warnings, and failure declarations.

**When to run:** Always run immediately after `bag_inspect`. Use the output to:
1. **Refine hypotheses** — error messages often name the exact failure mode ("slip detected", "non-finite covariance", "measurement rejected")
2. **Identify the incident window** — the first ERROR/FATAL message timestamps the onset
3. **Map the behavior tree** — INFO messages show task assignment, path planning, navigation start/stop
4. **Discover nodes involved** — the node name on each message tells you which components were active

**Typical usage patterns:**

```bash
# Fast triage: what errors occurred in this bag?
python3 scripts/rosout_extract.py <bag> --min-level ERROR

# Incident context: show WARN+ in a time window
python3 scripts/rosout_extract.py <bag> --window 09:01:00 09:02:30 --min-level WARN

# Auto-context: find ERRORs and show 10s of INFO+ context around them
python3 scripts/rosout_extract.py <bag> --min-level ERROR --context-secs 10

# Focus on specific subsystem
python3 scripts/rosout_extract.py <bag> --min-level WARN --node-filter "estimator|controller"

# Keyword search at any severity
python3 scripts/rosout_extract.py <bag> --keyword "slip" "non-finite" "covariance"
```

**Output includes:** severity breakdown, top nodes by message count, nodes with ERROR/FATAL, and all matching messages with timestamps and source file:line references.

**Integration with hypothesis workflow:** After reading the rosout output, update your hypothesis table — rosout often reveals the exact failure chain in text before you confirm it numerically. For example, seeing `"slip detected! Velocity decreased by 0.69 m/s"` followed by `"encountered non-finite value inf in covariance"` immediately tells you the causal sequence.

### Step 1b Reasoning Checkpoint (mandatory)

After reading rosout output, produce this explicitly:

```
REASONING CHECKPOINT — Step 1b: Rosout Narrative

Incident window identified: [first ERROR timestamp] to [last ERROR timestamp]
Failure sequence (from rosout text):
  1. [timestamp]: [what happened — quote the message]
  2. [timestamp]: [what happened next]
  3. ...
Nodes involved: [list nodes that produced ERROR/WARN messages]
Claimed cause vs. rosout narrative: [does rosout match or contradict the issue description?]

Hypothesis update from rosout:
  Ha: [strengthened/weakened/unchanged] — rosout says "[quote]" which [supports/contradicts] Ha because [reason]
  Hb: [strengthened/weakened/unchanged] — [reason]
  Hc: [strengthened/weakened/unchanged] — [reason]

ROSOUT TELLS THE WHAT, NOT THE WHY:
  What rosout revealed: [the failure sequence in plain text]
  What rosout CANNOT explain: [the mechanism — why did the estimator diverge? why did covariance collapse?]
  Numeric verification needed: [specific topic+fields to check, and what they would show if rosout's narrative is mechanistically correct]
```

**Why this checkpoint matters:** Rosout is seductive — it tells a clear story in human-readable text. Without this checkpoint, investigators accept rosout's narrative as the RCA and stop investigating. But rosout only shows WHAT the software reported, not WHY it happened. The checkpoint forces you to identify what numeric analysis is still needed.

**CRITICAL: Rosout tells the WHAT, not the WHY.** Rosout text reveals *what the software reported* — error names, state transitions, failure declarations. But it cannot show *why* it happened — that requires numeric topic analysis. For example:
- Rosout says: `"slip detected! Velocity decreased by 0.69 m/s"` — but doesn't explain why the velocity dropped
- Numeric topics show: covariance collapsed 185× at 33.621, velocity estimate crashed to 0.316 while odom was steady at 0.998 — proving the estimator diverged first, not a physical slip
- Rosout says: `"encountered non-finite value inf in covariance"` — but doesn't show the 49ms gap between covariance collapse and velocity crash
- Numeric topics show: the Kalman gain amplification from near-zero covariance, which rosout has no visibility into

**Always follow rosout with numeric analysis.** Use rosout to identify *what* failed and *when*, then use cross_correlate, timeline_extract, and frequency_check to determine *why* and build the mechanistic causal chain. The RCA conclusion must cite evidence from **both** rosout (for the failure narrative) and numeric topics (for the engineering mechanism).

**Note:** Not all bags contain `/rosout` — it depends on the recording configuration. If absent, the script reports this and you proceed with numeric topics as before.
