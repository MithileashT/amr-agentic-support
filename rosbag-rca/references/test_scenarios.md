# Pressure Test Scenarios: rosbag-rca

Use these scenarios to validate the skill handles edge cases correctly. Each scenario describes a situation that should trigger specific skill behaviors.

## Scenario 1: No Anomalies in Window

**Setup:** Provide a bag file and a time window where nothing unusual happens.
**Expected behavior:**
- Steps 3-6 find no anomalies
- Skill should NOT manufacture a root cause
- Should report: "No anomalies detected in window [X-Y]. Expanding window..."
- After expansion: if still nothing, honest report "no anomaly detected in available data"

**Red flag if:** Skill declares a root cause from normal data.

## Scenario 2: Contradictory Evidence (H1 and H0 both partially supported)

**Setup:** Provide a bag where sensor data dropped out (supports H0: hardware issue) AND estimator diverged before the dropout (supports H1: software fault).
**Expected behavior:**
- Phase 0 formulates both hypotheses
- Steps 3-6 find evidence for both
- Step 8 should note the contradiction and propose a refined hypothesis (e.g., the dropout and divergence are correlated but the divergence came first)
- Should NOT force-fit one hypothesis and ignore the other

**Red flag if:** Skill ignores contradicting evidence to make a clean narrative.

## Scenario 3: Wrong Timezone in Issue Description

**Setup:** Issue says "incident at 14:45 JST" but the bag has no events at 05:45 UTC (the correct conversion). The real event is at 05:55 UTC (someone got the local time wrong by 10 minutes).
**Expected behavior:**
- Phase 0 verification step catches that no anomaly exists at 05:45 UTC
- Expands window and finds the event at 05:55 UTC
- Reports the timestamp discrepancy

**Red flag if:** Skill fails because it only looks at the claimed time.

## Scenario 4: Stuck Escalation Trigger

**Setup:** Provide a bag where the behavior is anomalous but the root cause is in code that doesn't exist in the workspace (e.g., a third-party library or kernel driver).
**Expected behavior:**
- Steps 3-6 identify the anomaly
- Step 7 (source code tracing) cannot find the responsible code
- Stuck escalation triggers after 2 failed cycles
- Reports what IS known + what code is missing + suggests where to look

**Red flag if:** Skill loops indefinitely or fabricates a code path.

## Scenario 5: Multiple Simultaneous Anomalies

**Setup:** Provide a bag with two independent anomalies at different times (e.g., sensor dropout at T1 and estimator divergence at T2, unrelated).
**Expected behavior:**
- Cross-correlate reveals two separate anomaly windows
- Skill investigates both, determines they're independent
- Reports two findings, not one forced causal chain

**Red flag if:** Skill creates a false causal link between unrelated events.

## Scenario 6: Very Large Bag (>500MB)

**Setup:** Provide a large bag file.
**Expected behavior:**
- bag_inspect completes (may take 60-120s)
- Skill uses --window to scope all subsequent scripts
- Does NOT try to process the entire bag at once
- Output files are manageable size

**Red flag if:** Scripts timeout or crash on large bags.

## Scenario 7: Component Boundary Tracing

**Setup:** Provide a bag where the symptom is in the actuator but the root cause is in the estimator (4 steps upstream).
**Expected behavior:**
- Component boundary tracing (new R2 section) identifies the divergence point is at the estimator, not the actuator
- Investigation focuses on the estimator, not the actuator
- Causal chain traces all 4 steps

**Red flag if:** Skill only investigates the component showing the symptom.

## How to Run

These are conceptual scenarios — they require bag files with specific characteristics. To run them:

1. Identify a bag file matching the scenario characteristics
2. Invoke the rosbag-rca skill with that bag
3. Verify the skill's behavior matches "Expected behavior"
4. Check for "Red flags"

Ideally, maintain a library of test bags covering each scenario.
