# Convergence Checklist Template
# Used in Phase 8 (Hypothesis) by senior-support-lead
# ≥3 sources must converge for HIGH confidence

## Instructions

Fill in each source with findings from that phase.
Mark convergence: ✓ (supports hypothesis), ✗ (contradicts), N/A (not available).

## Checklist

```
Source          │ Finding                        │ Converges? │ Phase
────────────────┼────────────────────────────────┼────────────┼──────
Loki logs       │ <error pattern + volume>       │ ✓/✗/N/A    │ 4
Tempo traces    │ <span state + error count>     │ ✓/✗/N/A    │ 4
Rosbag data     │ <onboard sensor/state data>    │ ✓/✗/N/A    │ 4
DB analysis     │ <table anomaly/constraint>     │ ✓/✗/N/A    │ 4
Code analysis   │ <file:line trace + fix PR>     │ ✓/✗/N/A    │ 7
Slack engineers │ <quoted diagnosis + status>    │ ✓/✗/N/A    │ 6
Similar tickets │ <match confidence + resolution>│ ✓/✗/N/A    │ 2→8
```

## Confidence Mapping

| Converging Sources (✓) | Confidence Level |
|------------------------|-----------------|
| ≥4 | HIGH |
| 3 | HIGH (if no ✗) or MEDIUM (if any ✗) |
| 2 | MEDIUM |
| 1 | LOW |
| 0 | INCONCLUSIVE — escalate mode |

## Contradiction Handling

If any source is marked ✗ (contradicts):
1. Re-examine the evidence from that source
2. Check for data quality issues (wrong time window, wrong site, stale data)
3. If contradiction holds after re-examination → document it explicitly
4. If Slack ✗ vs Logs ✓ → trust logs (Halt Gate 2)
5. Reduce confidence by one level if unresolved contradictions remain

## Causal Chain Template

```
Step │ What                          │ Evidence Source     │ Confidence
─────┼───────────────────────────────┼────────────────────┼───────────
  1  │ Config/code root cause        │ Code trace (Ph.7)  │ HIGH/MED/LOW
  2  │ How it propagates             │ Code trace (Ph.7)  │
  3  │ Observable system effect      │ Traces/Rosbag (4)  │
  4  │ Log-visible result            │ Loki logs (Ph.4)   │
  5  │ Customer-visible symptom      │ ADO ticket (Ph.1)  │
```

Direction: Code → Behavior → Logs → Symptom → Customer (bottom-up causality).
