# Parallel Sub-Agent Dispatch

> **Related:** All investigation steps | **Use after:** [Steps 1+1b](steps1_orient.md) orientation complete

When the incident involves multiple independent subsystems (e.g., estimator AND controller AND sensor pipeline), dispatch parallel sub-agents to investigate each domain concurrently instead of sequentially.

## When to Dispatch

- **Multiple bags** from different robots or time ranges — one agent per bag
- **Independent subsystems** suspected — e.g., sensor frequency vs. estimator state vs. controller output
- **Multiple hypotheses** that can be tested independently against the same bag

## When NOT to Dispatch

- Investigations share state (e.g., timeline from Agent A needed to scope Agent B's window)
- Single linear causal chain — do these steps sequentially
- You haven't oriented yet (always run `bag_inspect` first to know what's in the bag)

## Dispatch Pattern

Each sub-agent gets:
1. **Bag path** and **time window** to investigate
2. **Specific hypothesis** to test (not "investigate everything")
3. **Which scripts to run** and with which arguments
4. **Expected output format** — a summary with timestamps, field values, and verdict

## Sub-Agent Task Template

Use this exact structure when dispatching sub-agents:

```
TASK: [one-line description]
BAG: [full bag path]
WINDOW: [HH:MM:SS HH:MM:SS (UTC)]
HYPOTHESIS: [which hypothesis/hypotheses this tests, and what finding would support/eliminate each]
SCRIPTS:
  1. [script_name.py] with args: [...]
  2. [script_name.py] with args: [...]
OUTPUT FORMAT:
  - One-paragraph summary
  - Key timestamps with exact values
  - Verdict per hypothesis: [Ha: supported/eliminated/unchanged, Hb: ...]
  - If inconclusive: what follow-up is needed
```

**Why this matters:** Unfocused agent prompts ("investigate the bag") produce unfocused results. Each agent must know exactly what hypothesis it's testing, which scripts to run, and how to structure its findings.

Example — 3 parallel investigations after orienting:

```
Agent 1: "Rosout triage + sensor health"
  → rosout_extract.py --min-level ERROR --context-secs 10
  → frequency_check.py on /robot/sensorbars and /robot/odom, window 04:49:28-04:49:40
  → Report: what did the software report as errors? Were sensors publishing steadily?

Agent 2: "Track estimator state"
  → timeline_extract.py on /robot/estimated_state, fields: status, twist.twist.linear.y, pose_covariance[1]
  → anomaly "status != 0" "twist.twist.linear.y < -0.1"
  → Report: when did anomalies start, what were the values?

Agent 3: "Compare controller vs. odom"
  → cross_correlate.py on /robot/cmd_vel:linear.y vs /robot/odom:twist.twist.linear.y
  → Report: did velocity command and actual velocity diverge? When?
```

## After Agents Return

1. Review each summary — note timestamps where anomalies appear
2. Cross-reference timelines across agents to build causal chain
3. If one agent's findings narrow the window, run a focused follow-up
4. **Synthesize rosout + numeric evidence into a unified conclusion:**
   - Rosout provides the *what*: error text, node names, source file:line, behavior tree transitions
   - Numeric topics provide the *why*: exact values, divergence timing, covariance evolution, frequency health
   - The conclusion must cite **both** — a finding supported only by rosout text is incomplete (it shows the symptom, not the mechanism); a finding supported only by numeric data lacks the software's own narrative
   - Example: "Rosout confirms slip detected at 33.768 (estimator.cpp:307) → covariance inf → navigation failed. Cross-correlation proves the estimator diverged at 33.650 (est_vy=0.316, odom_vy=0.994) — 118ms before the slip detector fired. Timeline shows covariance collapsed 185× at 33.621 from sensorbar re-acquisition. Root cause: no covariance floor at estimator.cpp:L1357."
