# Hypothesis-Driven Investigation: Framework & Standards

A reference for formulating, prioritizing, testing, and resolving hypotheses in root cause analysis. Grounded in established methodologies from aerospace incident investigation, reliability engineering, and scientific research.

---

## 1. Why Multiple Hypotheses Matter

The dual-hypothesis model (H1 vs H0) is a simplification of the scientific method that works for straightforward incidents. But real-world robot failures frequently involve:

- **Multiple independent faults** occurring in the same time window
- **Interacting subsystems** where the causal chain crosses component boundaries
- **Ambiguous symptoms** consistent with 3+ different root causes
- **Partial causes** where no single hypothesis fully explains the data

**The Chamberlin Principle** (T.C. Chamberlin, 1890 — "The Method of Multiple Working Hypotheses"):
> *"The effort is to bring up into view every rational explanation of new phenomena, and to develop every tenable hypothesis respecting their cause. The investigator thus becomes the parent of a family of hypotheses: and, by his parental relation to all, he is forbidden to fasten his affections unduly upon any one."*

This principle, adopted by NASA's Mishap Investigation Board methodology, NTSB accident investigation, and modern SRE incident analysis, guards against **premature closure** — the tendency to lock onto the first plausible explanation and unconsciously filter out contradicting evidence.

---

## 2. Hypothesis Generation Methods

### 2.1 Fault Tree Analysis (FTA) — Top-Down Decomposition

**Standard:** IEC 61025, used in aerospace (NASA, ESA), nuclear, and automotive (ISO 26262).

Start from the **top event** (the observed failure) and decompose into all possible causes using AND/OR logic gates:

```
                    ESTIMATED_STATE_NOT_FINITE
                              │
                         [OR gate]
                    ┌─────────┼─────────┐
                    │         │         │
              Covariance   NaN in    Overflow in
              set to INF   estimate  pose data
                    │
               [OR gate]
          ┌─────────┼─────────┐
          │         │         │
    Slip detector  Manual   Timeout
    fired          reset    handler
          │
     [OR gate]
     ┌────┼────┐
     │    │    │
  Real  False  Sensor
  slip  slip   fault
```

**How to use:** After intake, draw the fault tree for the observed symptom. Each leaf node becomes a candidate hypothesis. Prune leaves that are untestable from available data.

### 2.2 FMEA-Informed Enumeration — Bottom-Up from Components

**Standard:** IEC 60812 / SAE J1739, used in automotive, medical devices, and industrial robotics.

For each component in the causal chain, enumerate its failure modes:

| Component | Failure Mode | Effect on System | Detectable in Bag? |
|-----------|-------------|------------------|---------------------|
| Wheel encoder | Missed pulses | Odom velocity drops | Yes — frequency_check gaps |
| Wheel encoder | Drift/bias | Odom velocity offset | Yes — cross_correlate vs ground truth |
| Estimator | Kalman overcorrection | False velocity estimate | Yes — estimated vs odom divergence |
| Estimator | Measurement rejection | Locks in bad state | Yes — diagnostic topic |
| Controller | Stale data | Commands based on old estimate | Yes — timestamp comparison |
| Floor surface | Low friction | Wheels slip | Partially — odom + IMU signature |

**How to use:** List the 3-5 components involved in the incident. For each, enumerate 2-3 failure modes. Each failure mode that's testable from bag data becomes a hypothesis.

### 2.3 Kepner-Tregoe Problem Analysis — IS / IS NOT

**Standard:** Kepner-Tregoe rational process, widely used in manufacturing and IT operations.

Define the problem boundaries before hypothesizing:

| Dimension | IS | IS NOT |
|-----------|-----|--------|
| **What** | Estimated velocity diverged from odom | Pose estimate did not diverge |
| **Where** | Y-axis only, during straight-line motion | Not X-axis, not during turns |
| **When** | 05:45:03.300, mid-operation | Not at startup, not at shutdown |
| **Extent** | Single robot (robot27), this run only | Not fleet-wide |

**How to use:** The IS/IS NOT boundaries constrain which hypotheses are viable. A hypothesis that predicts both X and Y divergence is inconsistent with "IS NOT X-axis."

### 2.4 Pattern-Based Generation — Known Failure Library

From prior incidents, generate hypotheses matching known patterns:

| Pattern | Signature | Check |
|---------|-----------|-------|
| Kalman overcorrection | estimated diverges before odom changes | cross_correlate estimated vs odom |
| Physical wheel slip | odom drops while cmd_vel steady | cross_correlate odom vs cmd_vel |
| Sensor dropout | frequency gap in sensor topic | frequency_check |
| Timing glitch | publication gap > 2× normal period | frequency_check + timeline |
| State machine deadlock | status stuck, no transitions | state_transitions |
| Configuration error | parameter value out of range | msg_inspect on param topics |

---

## 3. Hypothesis Prioritization

With multiple hypotheses, you cannot (and should not) test them all equally. Prioritize using the **ICE framework** adapted from reliability engineering:

### 3.1 ICE Scoring

| Factor | Question | Score |
|--------|----------|-------|
| **I — Impact** | If this hypothesis is correct, how severe is the root cause? | 1-3 |
| **C — Confidence** | Based on the symptom signature, how likely is this hypothesis? | 1-3 |
| **E — Ease of testing** | How quickly can I test this from the available bag data? | 1-3 |

**Score = I × C × E** (max 27). Test highest-scoring hypotheses first.

### 3.2 Example Scoring

For the NX-MINAMINO-001 incident (robot27 slip → MA):

| Hypothesis | I | C | E | Score | Order |
|-----------|---|---|---|-------|-------|
| Ha: Estimator Kalman overcorrection | 3 | 3 | 3 | 27 | **1st** |
| Hb: Physical wheel slip (floor) | 3 | 1 | 3 | 9 | 3rd |
| Hc: Sensor (encoder) dropout | 2 | 2 | 3 | 12 | 2nd |
| Hd: Controller stale data race | 2 | 1 | 2 | 4 | 4th |

**Rationale:** Ha scores highest because the symptom signature (estimated diverges before odom) strongly matches Kalman overcorrection, it's high impact (systemic if true), and testing is easy (cross-correlate). Hb is low confidence because the signature doesn't match physical slip.

### 3.3 Minimum Hypothesis Count

| Situation | Min Hypotheses | Rationale |
|-----------|---------------|-----------|
| Clear symptom, known pattern | 2 | May still be a coincidental pattern match |
| Ambiguous symptoms | 3-4 | Need to cover the possibility space |
| Novel failure mode | 4-5 | No prior pattern to rely on; cast wide net |
| Multiple simultaneous anomalies | 3+ per anomaly cluster | Each cluster may have independent causes |

**Hard rule: never fewer than 2 hypotheses.** Even when the cause seems obvious, at minimum formulate the "this is not what it looks like" alternative.

---

## 4. Testing Protocol

### 4.1 Strong Inference (Platt, 1964)

**Standard:** John R. Platt's "Strong Inference" method, published in *Science*. Adopted by NASA GSFC for anomaly resolution.

The procedure:
1. **Devise alternative hypotheses** (done in generation)
2. **Design a crucial experiment** that eliminates one or more hypotheses
3. **Execute the experiment** and iterate

**Crucial experiment = a test whose outcome eliminates at least one hypothesis regardless of the result.**

Example:
```
Test: Cross-correlate estimated_state vel_y vs odom vel_y at 100ms buckets.

If estimated diverges BEFORE odom drops:
  → Eliminates Hb (physical slip), supports Ha (estimator fault)
  → Eliminates Hc (encoder dropout — encoder would drop first)

If odom drops BEFORE or SIMULTANEOUSLY with estimated:
  → Eliminates Ha (estimator fault alone), supports Hb or Hc
```

This single test eliminates 2 hypotheses. Design tests this way — maximize the elimination power per script run.

### 4.2 Evidence Classification

Borrowed from intelligence analysis (Heuer's *Psychology of Intelligence Analysis*):

| Category | Definition | Example |
|----------|------------|---------|
| **Diagnostic** | Strongly favors one hypothesis over others. Would be very unlikely under the alternative. | Estimated diverged 125ms BEFORE odom dropped — very unlikely under "physical slip" |
| **Consistent** | Compatible with a hypothesis but also compatible with others. Does not uniquely support it. | All sensors at expected frequency — consistent with both software and hardware fault |
| **Contradictory** | Directly inconsistent with a hypothesis. Forces revision or elimination. | Odom at 1.0 m/s when estimator shows 0.4 — contradicts "odom reported slip correctly" |
| **Absent** | Expected evidence that's missing. Can be as informative as present evidence. | No IMU spike at slip time — absent evidence of physical disturbance |

**Focus analysis time on diagnostic evidence** — it's the only type that distinguishes between hypotheses. Consistent evidence confirms but doesn't differentiate.

### 4.3 Elimination Tracking

Maintain a running status table throughout the investigation:

```
HYPOTHESIS STATUS

Ha: Estimator Kalman overcorrection    → ACTIVE    [2 diagnostic, 1 consistent]
Hb: Physical wheel slip                → ELIMINATED [1 contradictory: odom steady when est diverged]
Hc: Sensor (encoder) dropout           → ELIMINATED [1 contradictory: 100Hz, 0 gaps > 13ms]
Hd: Controller stale data race         → ACTIVE    [0 diagnostic, 1 consistent]

Active hypotheses: Ha, Hd → test Hd next
```

Update this table after every script run. It provides:
- **Progress visibility** — how many hypotheses remain
- **Bias protection** — forces you to acknowledge evidence against favored hypotheses
- **Direction** — which hypothesis to test next (the remaining active one with lowest confidence)

---

## 5. Multi-Hypothesis Resolution

### 5.1 Resolution Categories

Not every investigation yields a clean single answer. Classify the outcome honestly:

| Outcome | When | Report As |
|---------|------|-----------|
| **Single root cause** | One hypothesis supported, all others eliminated | "Root cause: Ha (estimator overcorrection)" |
| **Contributing factors** | One primary cause + one or more enablers | "Root cause: Ha. Contributing: Hd (stale data widened the vulnerability window)" |
| **Multiple independent causes** | Two+ unrelated faults in same window | "Two independent issues found: Ha at T1, Hc at T2" |
| **Narrowed but unresolved** | Eliminated some hypotheses but couldn't confirm the remaining one(s) | "Eliminated Hb, Hc. Remaining: Ha (likely) and Hd (possible). Need [X] to differentiate." |
| **Inconclusive** | No hypothesis clearly supported or eliminated | "Data insufficient to determine root cause. Eliminated: none. Need: [specific data]." |

**Never force a "single root cause" when the evidence supports "contributing factors" or "narrowed but unresolved."** False certainty is worse than honest uncertainty.

### 5.2 Confidence Levels

Borrow from intelligence assessment standards (US Intelligence Community Directive 203):

| Level | Definition | When to Use |
|-------|-----------|-------------|
| **High confidence** | Multiple diagnostic evidence items, no contradictory evidence, code path traced | "Estimator overcorrection at L107 — cross-correlate + odom zoom + code trace all confirm" |
| **Moderate confidence** | Diagnostic evidence supports it, but some evidence is ambiguous or absent | "Likely estimator overcorrection — timing fits but we couldn't inspect the Kalman gain value directly" |
| **Low confidence** | Consistent evidence only, or contradictory evidence partially addressed | "Possibly stale data — timestamp gaps are suspicious but not conclusive" |

### 5.3 Bayesian Reasoning (Informal)

You don't need to compute formal probabilities. But think in Bayesian terms:

1. **Prior probability** — before looking at data, how likely is each hypothesis? (Use pattern library + ICE score)
2. **Likelihood ratio** — given this evidence, how much more/less likely is each hypothesis? (Diagnostic evidence has high LR, consistent evidence has LR ≈ 1)
3. **Posterior** — after all evidence, what's the relative ranking?

When writing the resolution, make the reasoning explicit:
> "Ha started as the most likely hypothesis (known pattern from Robot24). The cross-correlate data (estimated diverged 125ms before odom) is highly diagnostic for Ha and contradictory to Hb. The frequency check eliminates Hc. The remaining weak candidate Hd was tested via timestamp analysis and showed no stale data. Final: Ha supported with high confidence."

---

## 6. Common Pitfalls

| Pitfall | Description | Guard |
|---------|-------------|-------|
| **Premature closure** | Locking onto first plausible hypothesis | Require ≥2 hypotheses; test the alternative even when the primary looks right |
| **Confirmation bias** | Searching only for evidence that supports the favored hypothesis | Evidence tagging ([Ha]/[Hb]/[neutral]); pre-synthesis verification gate |
| **Anchoring** | Issue description's claimed cause dominates thinking | Ha should support the claim, but Hb-Hd should challenge it from different angles |
| **Availability bias** | Recent or dramatic incidents dominate hypothesis space | Use FTA/FMEA systematically, not just "what happened last time" |
| **Narrative coherence** | Preferring hypotheses that make a clean story over messy-but-true alternatives | Allow "contributing factors" and "multiple independent causes" as outcomes |
| **Absent evidence fallacy** | "No evidence of X, therefore X didn't happen" | Distinguish "tested and not found" from "not tested." Only the former eliminates. |

---

## 7. Framework Summary for Rosbag RCA

```
Phase 0 Hypothesis Workflow:
                                 
1. INTAKE          Extract: what, when, where, claimed cause, available data

2. GENERATE        Use ≥2 methods from Section 2:
                    • FTA (top-down from symptom)
                    • FMEA (bottom-up from components)
                    • Pattern matching (known failure library)
                    • IS/IS NOT boundaries
                   
3. PRIORITIZE      ICE score each hypothesis (Impact × Confidence × Ease)
                   Minimum 2, typically 3-5 hypotheses

4. PLAN            Design crucial experiments that maximize elimination power
                   Each script run should discriminate between ≥2 hypotheses

5. TEST            Execute scripts, classify evidence (diagnostic/consistent/contradictory/absent)
                   Update elimination tracking table after each run

6. RESOLVE         Classify outcome (single cause / contributing factors / 
                   multiple independent / narrowed / inconclusive)
                   Assign confidence level (high / moderate / low)
                   
7. REPORT          All hypotheses listed — tested and eliminated, tested and supported,
                   or not tested and why
```

---

## References

- Chamberlin, T.C. (1890). "The Method of Multiple Working Hypotheses." *Science*, 15(366), 92-96.
- Platt, J.R. (1964). "Strong Inference." *Science*, 146(3642), 347-353.
- Heuer, R.J. (1999). *Psychology of Intelligence Analysis*. Center for the Study of Intelligence, CIA.
- IEC 61025: Fault Tree Analysis (FTA).
- IEC 60812 / SAE J1739: Failure Modes and Effects Analysis (FMEA).
- NASA-STD-8719.17: NASA Requirements for Ground-Based Root Cause Analysis.
- Kepner, C.H. & Tregoe, B.B. (1965). *The Rational Manager*. McGraw-Hill.
- US Intelligence Community Directive 203: Analytic Standards.
