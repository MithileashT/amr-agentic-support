---
name: rosbag-rca
description: "Use when analyzing .bag files to investigate robot incidents — slip events, sensor dropouts, controller faults, estimator divergence, navigation failures, or any ROS1 rosbag-based debugging"
---

# Rosbag RCA

Investigate ROS1 rosbag files systematically using bundled Python scripts. All scripts use `rosbag` + `numpy` (no custom message compilation needed — raw deserialization).

## Modular Architecture

This skill uses **phase-based modular loading** to keep context focused. The core file (this document) contains Phase 0 (always needed), the reasoning framework, the rubric, and tips. Detailed step guidance lives in separate files under `phases/` — **load each phase file only when you enter that step.**

```
rosbag-rca/
  SKILL.md                              ← You are here (core + Phase 0 + reasoning framework)
  phases/
    steps1_orient.md                    ← Steps 1+1b: bag_inspect + rosout_extract
    step2_structure.md                  ← Step 2: msg_inspect
    step3_frequency.md                  ← Step 3: frequency_check
    step4_timeline.md                   ← Step 4: timeline_extract
    step5_cross_correlate.md            ← Step 5: cross_correlate (critical hypothesis test)
    step6_transitions_zoom.md           ← Steps 6+6b: state_transitions + zoom-in + diagnostics
    step7_code_trace.md                 ← Step 7: source code tracing
    step7b_hal_firmware.md              ← Step 7b: base controller / HAL / firmware deep-dive (conditional)
    step8_resolution.md                 ← Step 8: hypothesis resolution + stuck escalation
    step9_report.md                     ← Step 9: RCA report template + rubric evidence + patterns
    parallel_dispatch.md                ← Parallel sub-agent dispatch pattern
  references/
    hypothesis_framework.md             ← Full theoretical grounding (Chamberlin, FTA, FMEA, etc.)
    agentic_rca_architecture.md         ← Multi-agent RCA system design
    syntax_reference.md                 ← Field path, anomaly expression, time format syntax
    test_scenarios.md                   ← Test scenarios
  scripts/
    bag_inspect.py, rosout_extract.py, msg_inspect.py, frequency_check.py,
    timeline_extract.py, cross_correlate.py, state_transitions.py
```

**How to load:** Use `read_file` on `rosbag-rca/phases/<filename>` (workspace-relative) when entering each step. Each file is self-contained with script commands, reasoning templates, and detailed guidance.

## Prerequisites

```bash
pip install rosbags numpy pyyaml rospkg   # standalone reader (no ROS install needed)
export SCRIPTS=rosbag-rca/scripts  # used in all phase files as scripts/
```

**Compatibility shim:** The scripts use `import rosbag` (ROS1 API). A compatibility shim at `scripts/rosbag.py` transparently wraps the standalone `rosbags` library to provide the `rosbag.Bag` API. No ROS1 apt package needed — the shim uses `rosbags.rosbag1.Reader` + `rosbags.typesys` for deserialization.

**Script paths:** All phase files reference scripts as `scripts/script_name.py`. This means `rosbag-rca/scripts/script_name.py` (workspace-relative). Set `$SCRIPTS` and use `$SCRIPTS/script_name.py`, or substitute the full path.

## Phase 0: Issue Intake & Hypothesis Formulation

**This phase decides everything.** Before touching any bag file or running any script, reason through the issue description to formulate competing hypotheses and a verification plan. Skipping this produces unfocused investigations that confirm bias instead of finding truth.

### Intake

Extract from the issue description:
1. **What happened?** — The observed failure (e.g., "robot stopped", "slip detected", "navigation drift")
2. **When?** — Timestamp, timezone, and how precise it is (exact second vs. "around 2pm")
3. **Where?** — Robot ID, location, what operation was in progress
4. **What's claimed?** — Any proposed cause or explanation already provided
5. **What data is available?** — Bag files, logs, screenshots, videos

### Hypothesis Formulation

For every investigation, generate **multiple competing hypotheses** — never just one. A single hypothesis leads to confirmation bias; two may miss interacting causes. The goal is to cover the plausible failure space, then efficiently eliminate.

See [references/hypothesis_framework.md](references/hypothesis_framework.md) for the full theoretical grounding (Chamberlin's Multiple Working Hypotheses, Fault Tree Analysis, FMEA, Kepner-Tregoe, Strong Inference, Bayesian reasoning, evidence classification).

#### Generation (minimum 2, typically 3–5)

Use at **least two** of these methods to generate candidate hypotheses:

1. **Top-down (Fault Tree):** Start from the observed failure, decompose via OR gates into all possible causes. Each leaf = candidate hypothesis.
2. **Bottom-up (FMEA):** List the 3–5 components in the causal chain. For each, enumerate failure modes that are testable from bag data.
3. **Pattern matching:** Check known failure patterns from prior incidents (see Known Failure Library below).
4. **IS/IS NOT boundaries:** Define what the problem IS and IS NOT (which axis, which robot, which time, which operation) — this eliminates hypotheses that predict the wrong scope.

##### Known Failure Library

| Pattern | Signature | Check |
|---------|-----------|-------|
| Estimator overcorrection (Kalman) | Velocity estimate diverges from odom, covariance collapse | cross_correlate estimated vs odom, covariance timeseries |
| Physical wheel slip | Odom drops before estimator diverges, floor condition known | odom vel vs cmd_vel, slip detector timing |
| Sensor dropout (encoder/sensorbar) | Frequency gaps, zero-value bursts | frequency_check on sensor topics |
| Timing glitch / stale data | cmd_vel lags estimated by >20ms | timestamp comparison across control loop |
| Config error | Unexpected parameter values, wrong frame IDs | rosout WARN+, param dump |
| Blocked goal (planner) | BLOCKED_GOAL error (Error 55), robot close to goal but can't reach | costmap analysis, AMCL pose, realsense pointcloud near goal, `/move_base/result` |

| Situation | Min Hypotheses |
|-----------|---------------|
| Clear symptom, known pattern | 2 |
| Ambiguous symptoms | 3–4 |
| Novel failure mode | 4–5 |
| Multiple simultaneous anomalies | 3+ per anomaly cluster |

#### Prioritization (ICE Scoring)

Score each hypothesis to decide testing order:

| Factor | Question | Score |
|--------|----------|-------|
| **I — Impact** | If correct, how severe is the root cause? | 1–3 |
| **C — Confidence** | Based on symptom signature, how likely? | 1–3 |
| **E — Ease of testing** | How quickly testable from bag data? | 1–3 |

**Score = I × C × E** (max 27). Test highest-scoring first.

#### Output: Hypothesis Table

```
┌──────────────────────────────────────────────────────────────────┐
│  HYPOTHESIS TABLE                                                │
│                                                                  │
│  ID │ Hypothesis                          │ I │ C │ E │ Score   │
│  ───┼─────────────────────────────────────┼───┼───┼───┼──────── │
│  Ha │ Estimator Kalman overcorrection     │ 3 │ 3 │ 3 │ 27     │
│  Hb │ Physical wheel slip (floor)         │ 3 │ 1 │ 3 │  9     │
│  Hc │ Sensor (encoder) dropout            │ 2 │ 2 │ 3 │ 12     │
│  Hd │ Controller stale data race          │ 2 │ 1 │ 2 │  4     │
│                                                                  │
│  Testing order: Ha → Hc → Hb → Hd                               │
│  Crucial experiments designed below                              │
└──────────────────────────────────────────────────────────────────┘
```

#### Crucial Experiments (Strong Inference)

Design each test to **eliminate at least one hypothesis regardless of the outcome** (Platt's Strong Inference method):

```
Test 1: Cross-correlate estimated_state vel_y vs odom vel_y (100ms buckets)
  If estimated diverges BEFORE odom → eliminates Hb, supports Ha
  If odom drops BEFORE estimated   → eliminates Ha, supports Hb/Hc
  → Tests: Ha, Hb, Hc simultaneously

Test 2: frequency_check on /robot/odom, /robot/sensorbars
  If gaps found in odom             → supports Hc
  If no gaps                        → eliminates Hc
  → Tests: Hc

Test 3: Timeline extraction with timestamp comparison (estimated vs cmd_vel)
  If cmd_vel timestamps match estimated → eliminates Hd
  If cmd_vel lags estimated by >20ms    → supports Hd
  → Tests: Hd
```

**Good test design = maximum hypothesis elimination per script run.**

### Approach Alignment Check

Before proceeding, verify the investigation plan covers all active hypotheses:

```
┌─────────────────────────────────────────────────────┐
│  APPROACH ALIGNMENT CHECK                           │
│                                                     │
│  Issue claims: [restate the claimed cause]          │
│  Active hypotheses: Ha, Hb, Hc, ...                │
│                                                     │
│  Crucial experiments planned:                       │
│   Test 1: [script + args] → eliminates [Hx, Hy]    │
│   Test 2: [script + args] → eliminates [Hz]         │
│   Test 3: [script + args] → eliminates [Hw]         │
│                                                     │
│  Coverage check:                                    │
│   Every hypothesis has ≥1 test that can eliminate it│
│   [YES / NO — which hypothesis is untestable?]      │
│                                                     │
│  Verdict: approach aligns / needs adjustment        │
└─────────────────────────────────────────────────────┘
```

**Output this check explicitly before running any scripts.** If any hypothesis has no test that can eliminate it, either redesign the test or flag the hypothesis as untestable from available data.

### Verification-First Principle

**Always verify claims before building on them.** The issue description may contain:
- Incorrect timestamps (wrong timezone, off by minutes)
- Misidentified root cause (symptom mistaken for cause)
- Incomplete causal chain (real cause is upstream of what's described)
- Correct diagnosis (the claim is exactly right)

The first script runs should **verify the basic facts** in the issue description:
1. Does the bag cover the reported time window?
2. Does the claimed event actually appear in the data?
3. Are the reported values/states accurate?

Only after verification passes do you proceed to the full investigation workflow.

### Example

**Issue:** "Robot24 slip detected at 13:49:32 JST. Suspected cause: estimator lost tape measurements in tapeless corridor."

```
HYPOTHESIS TABLE

ID │ Hypothesis                                │ I │ C │ E │ Score
───┼───────────────────────────────────────────┼───┼───┼───┼──────
Ha │ Tapeless zone → estimator overcorrection  │ 3 │ 3 │ 3 │ 27
Hb │ Physical wheel slip (floor traction)      │ 3 │ 1 │ 3 │  9
Hc │ Sensorbar hardware dropout                │ 2 │ 2 │ 3 │ 12
Hd │ Timing jitter in estimator update cycle   │ 1 │ 1 │ 2 │  2

Testing order: Ha → Hc → Hb → (Hd only if others fail)

APPROACH ALIGNMENT CHECK

Issue claims: Estimator lost tape → slip detected
Active hypotheses: Ha, Hb, Hc, Hd

Crucial experiments:
  Test 1: cross_correlate estimated_state vel_y vs odom vel_y
    → If estimated diverges first: eliminates Hb, supports Ha
    → If odom drops first: eliminates Ha, supports Hb/Hc
  Test 2: frequency_check on sensorbars, odom
    → If sensorbar gaps: supports Hc
    → If no gaps: eliminates Hc
  Test 3: timeline_extract on sensorbars tape count
    → If tape count drops to 0: supports Ha (tapeless zone trigger)
    → If tape count stays >0: challenges Ha's mechanism

Coverage: all hypotheses have ≥1 eliminating test ✓

Verification first: confirm slip event exists at 04:49:32 UTC
(13:49:32 JST = 04:49:32 UTC) in estimated_state.status.
```

---

## Investigation Workflow

After Phase 0 (hypothesis formulation and initial verification), proceed through these steps. The order is flexible — let your hypotheses guide which steps matter most.

### Reasoning Framework (applies to ALL steps)

**Every data-gathering step (Steps 1–6b) requires explicit reasoning BEFORE and AFTER running a script.** Without this, investigations degrade into mechanical command-running that misses causal connections and fails to update beliefs.

#### Pre-Step Reasoning (output before running each script)

```
PRE-STEP REASONING — Step N: [step name]

Purpose: Why this step NOW? Which hypothesis does it test?
Predictions:
  If Ha is correct → expect to see [specific observable]
  If Hb is correct → expect to see [specific observable]
  If Hc is correct → expect to see [specific observable]
Decision criteria:
  [outcome X] → eliminates [Hy]
  [outcome Y] → supports [Hz]
```

**Why predictions matter:** If you don't state what you expect BEFORE seeing the data, you will unconsciously interpret ambiguous results to fit your favored hypothesis (confirmation bias). Written predictions create a commitment that the data can falsify.

#### Post-Step Reasoning Checkpoint (output after examining results)

```
REASONING CHECKPOINT — Step N: [step name]

Observation: [what the data actually showed — cite specific values and timestamps]
Expected vs. Actual:
  Ha predicted [X] → actual was [Y] → [match/mismatch]
  Hb predicted [X] → actual was [Y] → [match/mismatch]
Hypothesis update:
  Ha: [unchanged / weakened / strengthened / ELIMINATED — reason]
  Hb: [unchanged / weakened / strengthened / ELIMINATED — reason]
  Hc: [unchanged / weakened / strengthened / ELIMINATED — reason]
Surprise: [anything unexpected that doesn't fit ANY hypothesis — new hypothesis needed?]
Confidence: [low/medium/high] — [why]
Next step: [what to run next and WHY this follows from what you just learned]
```

**Critical rules:**
- **Never skip the checkpoint.** Even if results seem obvious, writing it out catches subtle contradictions.
- **"Unchanged" is a valid update** — but explain WHY this step was uninformative (was the test poorly designed?).
- **"Surprise" is the most important field.** Novel observations that don't fit any hypothesis are often the actual root cause. If you have a surprise, consider adding a new hypothesis before proceeding.
- **Connect each "Next step" to the hypothesis table.** Don't just say "run cross_correlate next" — say "run cross_correlate to test Ha's prediction that estimated velocity diverges before odom velocity."

#### Component Boundary Tracing

Robot systems follow a canonical data flow. When investigating, **always trace across component boundaries** — the root cause is rarely in the component that shows the symptom.

```
Sensor → Estimator → Controller → Actuator → Physical Robot → Sensor (loop)
```

At each boundary, check:
1. **Input vs Output** — does the component's output match what its input would predict?
2. **Timing** — did the symptom appear at this boundary before or after the next?
3. **Divergence** — cross-correlate the output of adjacent components to find where they diverge

**The divergence point is where the bug lives.** If the estimator output diverges from sensor input while the sensor is healthy, the bug is in the estimator — not the sensor that fed it, and not the controller that consumed it.

Example:
```
Sensor (odom): healthy at 1.0 m/s     ← check? ✓ steady
Estimator: drops to 0.4 m/s           ← check? ✗ DIVERGES from sensor
Controller: follows estimator (0.41)   ← check? ✓ correct given its input
Actuator: decelerates                  ← check? ✓ correct given command
Physical: wheels slow                  ← check? ✓ but slip detector fires
Sensor (odom): reads 0.32 m/s         ← check? ✓ correct — wheels DID slow
```

Root cause: Estimator. The symptom (slip) is 4 steps downstream.

### Step Guide

Load the relevant phase file when entering each step. Each file contains the script command, reasoning templates, and detailed guidance.

| Step | Purpose | Script | Load |
|------|---------|--------|------|
| **1+1b** | Orient: bag contents + rosout narrative | `bag_inspect.py`, `rosout_extract.py` | → `phases/steps1_orient.md` |
| **2** | Understand message structure | `msg_inspect.py` | → `phases/step2_structure.md` |
| **3** | Check frequency health (sensor dropouts) | `frequency_check.py` | → `phases/step3_frequency.md` |
| **4** | Extract timeline with anomaly markers | `timeline_extract.py` | → `phases/step4_timeline.md` |
| **5** | **Cross-correlate topics (critical test)** | `cross_correlate.py` | → `phases/step5_cross_correlate.md` |
| **6+6b** | State transitions + zoom-in + diagnostics | `state_transitions.py` | → `phases/step6_transitions_zoom.md` |
| **7** | Source code tracing (backward from symptom) | workspace search | → `phases/step7_code_trace.md` |
| **7b** | Base controller / HAL / firmware (conditional) | diagnostics analysis | → `phases/step7b_hal_firmware.md` |
| **8** | Hypothesis resolution + stuck escalation | — | → `phases/step8_resolution.md` |
| **9** | Generate RCA report (on request) | — | → `phases/step9_report.md` |
| **—** | Parallel sub-agent dispatch | — | → `phases/parallel_dispatch.md` |

**Typical flow:** Phase 0 → Step 1+1b → Step 3 → Step 5 (wide) → Step 4/6b (zoom) → Step 7 (→7b if HAL) → Step 8 → Step 9

**When to skip steps:**
- Skip Step 2 if you already know the message field paths from prior investigations
- Skip Step 6 if cross-correlation (Step 5) already resolved temporal ordering
- Skip parallel dispatch for single-component failures with a clear causal chain

---

## RCA Quality Rubric

Before declaring an RCA complete, score every item **Pass/Fail**. If any item is **Fail**, revise the analysis.

| # | Criterion | Pass Condition |
|---|-----------|---------------|
| 1 | **Data Grounding** | Root cause explicitly references a specific timestamped event from the bag data (not inferred, not approximate). **Cite in rubric:** exact timestamp, topic, field, value. |
| 2 | **Code Traceability** | RCA identifies the exact source file and line number (or function) in C++/Python that produced the faulty behavior. **Cite in rubric:** file:line for each code chain step. Must include the code chain from symptom to root cause (see Step 7). |
| 3 | **Depth of Reasoning** | At least 10 distinct logical steps connecting the physical bag data through the software to the root cause |
| 4 | **Completeness** | Fishbone (Ishikawa) analysis and 5 Whys are fully populated — no placeholders, no "TBD", no empty categories |

**How to apply:**

- After synthesizing the RCA, walk through each criterion explicitly
- For criterion 1: cite the **exact timestamp and topic/field value in the rubric table itself**. E.g.: "ROOT CAUSE at 05:45:03.300: estimated_state vel_y=0.403 while odom vel_y=0.996. Source: cross_correlate.py output."
- For criterion 2: cite the **exact file:line in the rubric table**. Not "found in estimator code" — cite "estimator_velocity.cpp L107".
- For criterion 3: number your reasoning steps — if you can't reach 10 distinct steps, the analysis is too shallow
- For criterion 4: every Fishbone category must have a substantive entry, and all 5 Whys must chain logically

See [references/agentic_rca_architecture.md](references/agentic_rca_architecture.md) for the full Evaluator Agent prompt that implements this rubric adversarially in a multi-agent setup.

---

## Syntax Reference

Field paths, anomaly expressions, and time window formats are documented in [references/syntax_reference.md](references/syntax_reference.md). Quick summary:

- **Fields:** `twist.twist.linear.y`, `pose_covariance[1]`, `bars[0].values[3]` — use `msg_inspect.py` to discover paths
- **Anomaly:** `"field.path OP value"` — operators: `!=`, `==`, `<`, `>`, `<=`, `>=`
- **Time:** `HH:MM:SS` or `HH:MM:SS.mmm` in UTC

---

## Tips

### Reasoning Discipline (most important)

- **Output every reasoning checkpoint.** The PRE-STEP and POST-STEP checkpoints at each step are not optional. They prevent confirmation bias, catch missed connections, and create an auditable trail of logical reasoning. If you skip them, the investigation will drift.
- **Predictions before data.** Always write what you EXPECT to see under each hypothesis BEFORE looking at the data. This is the single most effective anti-bias technique. If you read data first and explain it second, you will unconsciously construct a narrative that fits — even if it's wrong.
- **Update the hypothesis table after EVERY step**, not just at the end. The table should evolve throughout the investigation. If you're not updating it, you're not reasoning — you're just collecting data.
- **Surprises are signals, not noise.** When data contradicts ALL your hypotheses, don't dismiss it. Add a new hypothesis. The most important RCA findings often come from unexpected observations that don't fit any initial hypothesis.
- **Name the mechanism, not just the symptom.** "Estimator diverged" is a symptom. "Kalman gain amplified to 185× because covariance collapsed to near-zero after sensorbar re-acquisition without a covariance floor" is a mechanism. Every RCA must reach the mechanism level.
- **Temporal ordering = causality argument.** Always note WHICH signal changed FIRST. "A changed before B" is evidence that A caused B. "A and B changed at the same time" means your temporal resolution is too coarse — zoom in.

### Investigation Flow

- **Always start with Phase 0** — generate multiple hypotheses (minimum 2, typically 3–5) before running any script. Use ICE scoring to prioritize testing order.
- **Run rosout_extract early** — after `bag_inspect`, extract `/rosout` WARN+ messages. The text narrative often reveals the failure chain in plain English, letting you refine hypotheses before numeric analysis. Use `--context-secs 10` to auto-detect the incident window.
- **Design crucial experiments** — each script run should eliminate at least one hypothesis regardless of outcome (Strong Inference).
- **Track eliminations live** — update the hypothesis status table after every script run. See [references/hypothesis_framework.md](references/hypothesis_framework.md) for the full framework.
- Start broad (bag_inspect → msg_inspect), then narrow to specific windows and fields.
- **Zoom in progressively** — 100ms buckets → per-message timeline → grep at 10ms resolution. Each pass narrows the anomaly window.
- Use `--sample-rate` to avoid overwhelming output on high-frequency topics (100Hz = 100 msgs/sec).
- Cross-correlate is the key tool for comparing what two subsystems "saw" at the same moment.
- State transitions + context fields instantly answers "what was happening when state X changed?"
- **Check diagnostic topics** — after `bag_inspect`, look for topics with `debug`, `diagnostics`, `measurement_updates`, `rejected` in the name. These reveal internal decision-making.
- **Navigation failure topics** — for move_base / planner investigations, inspect these key topics:
  - `/move_base/result` — navigation outcome and error codes (e.g., Error 55 = BLOCKED_GOAL)
  - `/amcl_pose` — localization estimate + covariance (pose uncertainty)
  - `/move_base/global_costmap/costmap` — obstacle map state near goal
  - `/camera/depth/points` — realsense pointcloud (obstacle detection near goal)
- **Use rosout to bootstrap understanding** — rosout messages include source file:line references, making them a bridge between bag data and source code. When rosout says `[oks_navigation_estimator]: slip detected!`, you know exactly which node and often which file to trace into.
- **Never conclude from rosout alone** — rosout tells you *what the software reported* but not *why it happened*. In the real RCA on ticket #94459, rosout instantly showed "slip detected → non-finite covariance → navigation failed", but only numeric analysis revealed the actual mechanism: a 185× covariance collapse from a transient sensorbar re-acquisition (invisible to rosout) that amplified the Kalman gain and crashed the velocity estimate 49ms later. The conclusion must synthesize both: rosout for the failure narrative, numeric topics for the engineering mechanism.
- All 7 scripts work with any ROS1 bag — no hardcoded topic names, field names, or robot identifiers.
- **Loki as alternative data source** — for sites that forward AMR logs to central Loki (e.g., isdsig001), navigation error sequences visible in `/rosout` can be queried from Loki without downloading rosbags. This is sufficient for error chain analysis (error codes, state transitions, timing). However, rosbags remain essential for: raw sensor data (pointclouds, depth images), AMCL particle distribution, costmap state, and high-frequency control loop data.
- Dispatch parallel agents when investigating independent subsystems; merge findings afterward.
- **Always trace to source code** — knowing "what happened" is not enough. Find the exact code (file + line) that produced the behavior and understand why.
- **Backward tracing through call chains** — when tracing source code (Step 7), always trace BACKWARD from the symptom. Don't guess the cause and search forward — start at the error and follow the call chain upstream until you reach the origin.
- **Watch for feedback loops** — when a detector fires, always check if the triggering event was caused by the controller reacting to a prior software fault, not an external physical event.
- Always resolve all hypotheses explicitly — every hypothesis must end as SUPPORTED, ELIMINATED, or flagged as untestable — before writing the final RCA.
- Always score your RCA against the rubric before declaring it complete.
- **Offer to generate a shareable report** (Step 9) after the rubric passes. The `.md` file should be self-contained — readable by someone who wasn't part of the investigation.

---

## Advanced: Multi-Agent RCA Architecture

For scaling RCA beyond single-bag manual investigation to an autonomous multi-agent system, see [references/agentic_rca_architecture.md](references/agentic_rca_architecture.md). Read this when:

- Designing an automated RCA pipeline (LangGraph, MCP servers, AST-based code search)
- Building a multi-agent system that orchestrates telemetry extraction, code analysis, and synthesis
- Understanding why naive approaches fail (context rot, binary data overflow, linear pipeline fragility)
- Needing system prompt templates for Orchestrator, Data Extraction, Synthesis, and Evaluator agents
- Using the full adversarial Evaluator Agent prompt that enforces the RCA rubric

The reference covers: critique of sequential architectures, AST-based code search, MCP for telemetry abstraction, LangGraph hierarchical state management, Reflexion-pattern self-correction, and complete system prompts for a 4-agent RCA framework.
