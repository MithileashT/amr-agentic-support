# Step 8: Hypothesis Resolution

> **Previous:** [Step 7](step7_code_trace.md) or [Step 7b](step7b_hal_firmware.md) | **Next:** [Step 9](step9_report.md)

After gathering data and tracing to source code, resolve all hypotheses using the **elimination tracking table** and classify the outcome.

## Elimination Tracking (update throughout investigation)

```
HYPOTHESIS STATUS (final)

Ha: Estimator Kalman overcorrection → SUPPORTED  [3 diagnostic, 2 consistent]
Hb: Physical wheel slip             → ELIMINATED [1 contradictory: odom steady when est diverged]
Hc: Sensor (encoder) dropout        → ELIMINATED [1 contradictory: 100Hz, 0 gaps >13ms]
Hd: Controller stale data race      → ELIMINATED [1 contradictory: timestamps aligned within 2ms]
```

## Resolution Classification

Classify the outcome honestly — see [references/hypothesis_framework.md](../references/hypothesis_framework.md) §5 for full definitions:

| Outcome | When | Template |
|---------|------|----------|
| **Single root cause** | One hypothesis supported, rest eliminated | "Root cause: Ha. All alternatives eliminated." |
| **Contributing factors** | Primary cause + enabler(s) | "Root cause: Ha. Contributing: Hd (widened vulnerability)." |
| **Multiple independent** | 2+ unrelated faults | "Two issues: Ha at T1, Hc at T2 (independent)." |
| **Narrowed** | Some eliminated, remaining unresolved | "Eliminated Hb, Hc. Remaining: Ha (likely), Hd (possible). Need [X]." |
| **Inconclusive** | No hypothesis clearly supported | "Data insufficient. Eliminated: none/partial. Need: [specific data]." |

## Full Resolution Output

```
HYPOTHESIS RESOLUTION

Ha [Estimator overcorrection]: SUPPORTED (high confidence)
  Diagnostic evidence: estimated vel_y=0.403 at 05:45:03.300 while odom=0.996
  Diagnostic evidence: odom deceleration started 125ms AFTER estimator diverged
  Code path: estimator_velocity.cpp:L107 → estimator.cpp:L306 → movement_state.cpp:L145

Hb [Physical wheel slip]: ELIMINATED
  Contradictory: odom at 0.998 m/s at 05:45:03.415 — wheels spinning normally

Hc [Sensor dropout]: ELIMINATED
  Contradictory: odom 100.1Hz (0 gaps >13ms), sensorbars 100.0Hz (0 gaps >11ms)

Hd [Controller stale data]: ELIMINATED
  Contradictory: cmd_vel timestamps within 2ms of estimated_state — no staleness

Outcome: Single root cause (Ha)
Confidence: High — 3 diagnostic + 2 consistent evidence items, code path traced
Contributing factors: None identified
Remaining unknowns: What caused the initial large Kalman innovation (y) — transient noise?
```

If **all hypotheses are eliminated**, this is a significant finding — the failure mode is novel. Formulate new hypotheses based on what you've learned and iterate. If **multiple hypotheses survive**, design a differentiating test or report the ambiguity honestly.

## Stuck Escalation

If after **2 hypothesis reformulation cycles** (formulate → test → refute → reformulate → test → refute) you still cannot identify the root cause:

1. **Stop investigating.** Do not continue cycling.
2. **Document what IS known:**
   - What was ruled out (with evidence)
   - What remains unexplained
   - What the data shows but cannot explain
3. **Question the architecture** (from systematic-debugging): if 3+ things had to go wrong for this to happen, the system design is fragile — note this as a structural finding.
4. **Recommend next steps:**
   - What additional data would help (different bag, different time range, server-side logs)
   - Whether a different analysis path should be tried
   - Whether this needs a human expert's domain knowledge

**This is a feature, not a failure.** An honest "I traced this far, here's what I found and what I can't explain" is more valuable than a fabricated root cause.
