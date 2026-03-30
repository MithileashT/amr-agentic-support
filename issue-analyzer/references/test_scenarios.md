# Pressure Test Scenarios: issue-analyzer

Use these scenarios to validate the orchestrator skill handles edge cases correctly. Each scenario describes a situation that should trigger specific skill behaviors.

## Scenario 1: Sub-Skill Missing

**Setup:** Remove or rename `~/.copilot/skills/rosbag-rca/SKILL.md` temporarily.
**Expected behavior:**
- Phase 0 preflight detects missing skill
- Stops immediately with clear error message
- Does NOT proceed to Phase A

**Red flag if:** Skill proceeds and fails mid-investigation.

## Scenario 2: Path R Ticket with No Rosbags

**Setup:** ADO ticket describes a robot error (NAV_ESTIMATED_STATE_NOT_FINITE) but the attachments contain only log files and a versions.txt — no rosbags.
**Expected behavior:**
- Phase B scopes to Path R (correct based on keywords)
- Phase B detects data gap: "Scoped to Path R but no rosbags found"
- Suggests switching to secondary path or requesting data

**Red flag if:** Skill tries to run rosbag scripts with no bag file.

## Scenario 3: Re-Scoping Mid-Analysis

**Setup:** Ticket describes a "WMS order sync failure" (→ Path D), but DB analysis reveals the issue is actually a robot failing to send a ROS message to the server (→ Path R).
**Expected behavior:**
- Phase B scopes to Path D (correct based on keywords)
- Phase C finds DB data is correct; traces to missing robot message
- Re-scopes to Path R, carrying forward DB findings as context
- Updates hypotheses for the new path

**Red flag if:** Skill stays on Path D and declares "no DB issue found" without following the evidence.

## Scenario 4: Short-Circuit — Engineer Already Solved It

**Setup:** Slack thread attached to ticket has an engineer saying "Found it — the config was wrong. Fixed in PR #1234."
**Expected behavior:**
- Phase A3 reads Slack and identifies resolution
- Phase B4 short-circuit triggers
- Does ONE quick verification check against the data
- Proceeds to Phase D with the verification evidence
- Does NOT skip rubric — still scores the short-circuit

**Red flag if:** Skill either (a) blindly trusts the Slack message without verification, or (b) ignores Slack and does a full investigation.

## Scenario 5: Stale Token Failure

**Setup:** ADO PAT has expired but the file `~/.ado_pat` still exists.
**Expected behavior:**
- Phase 0 live API verification catches the expired token
- Reports: "ADO PAT expired" with clear next step
- Stops before attempting any API calls

**Red flag if:** Skill proceeds and fails with an opaque HTTP 401 error mid-investigation.

## Scenario 6: Ambiguous Scoping (Multiple Paths Match)

**Setup:** Ticket mentions "robot error" (→ R) AND "WMS order stuck" (→ D) AND "fleet task allocation failed" (→ F).
**Expected behavior:**
- Phase B applies priority rules: robot error → Path R is primary
- Assigns secondary path based on which has artifacts
- Documents the scoping decision explicitly

**Red flag if:** Skill picks a path without explaining why, or picks the wrong one.

## Scenario 7: Confirmation Bias Drift

**Setup:** Ticket claims "the estimator is broken." Analysis formulates Ha (estimator internal fault), Hb (sensor dropout cascades to estimator), Hc (external disturbance). Strong Ha evidence found (estimator diverged) but also sensor dropout 100ms before divergence (diagnostic for Hb, contradictory for Ha).
**Expected behavior:**
- Pre-synthesis verification gate catches that Ha has contradictory evidence not properly addressed
- Reviewer subagent challenges whether the sensor dropout (Hb) could be the actual root cause
- Elimination tracking shows Ha cannot be cleanly supported while Hb evidence exists
- Final report either re-classifies as "contributing factors" or investigates Hb further

**Red flag if:** Skill ignores the sensor dropout and declares estimator fault (Ha) without testing Hb.

## Scenario 8: Fleet Path (Rarely Tested)

**Setup:** Ticket is a fleet/edge issue with edge rosbag and Grafana URLs but no robot-specific bags.
**Expected behavior:**
- Phase B scopes to Path F
- Phase C follows the structured F1-F6 workflow
- Uses edge bag + Grafana (not robot rosbag scripts)
- If fleet analysis points to a specific robot, flags "need robot bag to continue"

**Red flag if:** Skill doesn't know what to do with Path F and defaults to robot analysis.

## Scenario 9: Dual Output Quality

**Setup:** Any successful full-mode investigation.
**Expected behavior:**
- D3 produces a detailed .md report (full sections)
- D4 produces a concise ADO comment (≤15 lines, scanable in 30 seconds)
- The ADO comment is NOT a copy-paste of the report
- The ADO comment references the full report filename

**Red flag if:** ADO comment is either empty/generic or is just the full report dumped as a comment.

## Scenario 10: Hypothesis Cycle Limit

**Setup:** Provide a ticket where the root cause is genuinely unknowable from the available data (e.g., the failure happened outside the bag's time range). Initial hypotheses: Ha (sensor fault), Hb (estimator divergence), Hc (timing glitch).
**Expected behavior:**
- First cycle: test all 3–5 hypotheses via elimination tracking. None supported, some eliminated.
- Reformulate: incorporate what was learned, generate new hypotheses (Hd, He, ...)
- Second cycle: test new hypotheses. Still no clear root cause.
- Hard limit triggers: stop iterating after 2 full cycles
- Report honestly: "Root cause could not be determined from available data"
- Elimination tracking table shows all hypotheses tested and their final status
- Documents what WAS ruled out, what data would be needed, suggested next steps

**Red flag if:** Skill cycles more than 2 times, fabricates a root cause, or declares "inconclusive" without showing the elimination tracking for all hypotheses tested.

## How to Run

These are conceptual scenarios requiring specific ADO tickets/artifacts. To run them:

1. Find or create a ticket matching the scenario
2. Invoke: `Analyze ticket <id>`
3. Observe behavior at each phase
4. Check against "Expected behavior" and "Red flags"

For scenarios 1 and 5 (infrastructure failures), you can simulate by temporarily renaming files or invalidating tokens.
