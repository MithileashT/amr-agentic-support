# Step 9: Generate RCA Report

> **Previous:** [Step 8](step8_resolution.md) | **Related:** [Parallel Dispatch](parallel_dispatch.md)

After the rubric passes, generate a standalone `.md` report the user can share. Create it only if the user asks (e.g., "create a report", "generate a doc", "I want to share this").

## Output Path

Save to the same directory as the bag file or issue folder:
```
<issue_dir>/RCA_<INCIDENT_ID>_<robot>_<error>.md
```

## Required Sections

The report must be **self-contained** — a reader with no prior context should understand the full story. Include every section below, in order:

1. **Incident Summary** — table with ticket ID, date/time (UTC + local), robot, site, error code, symptom, bag file, root cause (one line)
2. **Hypotheses** — All hypotheses from Phase 0 (Ha, Hb, Hc, ...) with ICE scores and testing order
3. **Evidence** — one subsection per data source used, each with:
   - Tool name and parameters used
   - Summary table with timestamps and values
   - Key observation (what this evidence proves)
   - Sources: rosout narrative, frequency check, cross-correlation, timeline, odom zoom-in, measurement rejection, state transitions — include all that were run
   - **Rosout evidence subsection** (if available): include the key ERROR/WARN messages from `/rosout` that bracket the incident, with timestamps and node names. These provide the human-readable narrative of what the software reported.
   - **Rosout + Numeric synthesis** (required): Every key finding in the Evidence section must cross-reference rosout text (the *what*) with numeric topic data (the *why*). A conclusion supported by only one source is incomplete. For example: rosout says "slip detected" (what) → cross-correlation shows estimator diverged 118ms earlier while odom was steady (why). This dual-source requirement ensures the RCA explains the mechanism, not just the symptoms.
3.x **Visual: Temporal Divergence Proof** (include when temporal ordering is the key causal argument) — ASCII timeline graph showing two or more signals over time, with annotations marking the divergence point, lag, and causal direction. Template:

   ```
   |signal| (unit)       ■ signal_A (source)     □ signal_B (source)

   [baseline] ┤■□■□■□■□■□■□■□■□── ── ──■■■■■■╲
              │                       ╲              ╲
   [mid]      ┤                        ╲              ■╲
              │                         □□             ■ ╲
              │                           □□       B   ■  ╲
              │                             □      drops■  ╲
   [failure]  ┤                              ●●    later ■  ╲
              │                            [marker]       ■
   [zero]     ┤── ── ── ── ──│── ── ── ── ── ── ── ── ── ■□
              └──────────────┼──────┼──────────────────────┼──→ t
                          [t_crash] [t_marker]          [t_stop]
                             ↑              ↑
                          A DROPS        [MARKER]
                          FIRST!         B FOLLOWS
                         (B flat)        (cause noted)
   ```

   **How to construct:** (a) Draw both signals tracking together at baseline, (b) show signal A crashing at the divergence timestamp while B stays flat, (c) annotate the failure marker (cov=INF, status change, etc.), (d) show B dropping only AFTER the marker — with the lag annotated, (e) add a caption: "The temporal ordering proves [software/hardware] cause: if [alternative cause], [signal B] would have [changed first/simultaneously]." This graph is worth more than the entire cross-correlation table for communicating the causal argument.
4. **Causal Chain** — numbered list of ≥10 steps from trigger to failure, each with the code location (file:line) where applicable
5. **Source Code Trace** — table mapping each step to exact file and line number, plus a prose explanation of the root cause code
6. **5 Whys** — table format, each "why" answered with a concrete finding
7. **Fishbone Diagram** — ASCII art covering Software, Controller, Detector, Sensors, Physics branches
8. **Hypothesis Resolution** — Elimination tracking table + resolution classification (single cause / contributing factors / multiple independent / narrowed / inconclusive) with evidence per hypothesis and confidence level
9. **RCA Quality Rubric** — 4-row table with PASS/FAIL and evidence for each criterion. **The evidence column must satisfy the rubric's own requirements:**
    - Criterion 1 (Data Grounding): cite **exact timestamp, full topic path, field name, and value** — e.g., "00:32:18.578 UTC: `/robot25/estimated_state` field `twist.twist.linear.x` = −0.397"
    - Criterion 2 (Code Traceability): cite **`package/src/file.cpp:Lxxx`** for every link in the code chain — not abbreviated file names
    - Criterion 3 (Depth): state the step count and cite unique findings
    - Criterion 4 (Completeness): confirm fishbone branches, 5 Whys levels, and hypothesis count
10. **Recommendations** — immediate fix (with code sketch), structural fix, monitoring improvements. Use the **defense-in-depth template** below.
11. **Data Sources** — table listing every tool run, its output file, and the bag path
12. **Pattern Match** (if applicable) — reference to prior incidents with the same root cause. Include:
    - Table of known instances (ticket, robot, site, date, speed, axis, trigger)
    - Whether severity is escalating across instances (speed, magnitude, frequency)
    - Clear statement of systemic scope: "N instances across M sites over K days"
    - If this is the 3rd+ instance, explicitly call it a **systemic fleet-wide issue** and state that the root fix would prevent all prior instances

## Cross-Incident Pattern Checking

After completing the hypothesis resolution (Step 8), before writing the report, **always check for prior incidents with the same root cause:**

1. **Search the issue directory** for prior RCA reports: `find <issues_dir> -name "RCA_*.md" -exec grep -l "<root_cause_keyword>" {} \;`
2. **Check ADO/ticket system** for related tickets with the same error code
3. **Compare mechanisms** — not just symptoms. Two incidents may have different error messages but the same underlying code path
4. **Track escalation** — are later instances worse (higher speed, larger magnitude, more sites)?
5. **Update the pattern count** in all prior reports if you find a new match

This is not optional for known recurring issues. If you skip pattern matching, you miss escalation signals and the RCA fails to communicate urgency.

## Recommendation Template: Defense-in-Depth

When writing recommendations, address **every layer** where a guard could have prevented the failure:

| Layer | Question | Example |
|-------|----------|---------|
| **L1: Input validation** | Could the faulty input have been caught at the boundary? | Clamp Kalman innovation: `std::clamp(y, -max, max)` |
| **L2: Processing guard** | Could the algorithm have self-limited? | Bound velocity estimate rate-of-change per update cycle |
| **L3: Output validation** | Could the faulty output have been caught before publishing? | Check estimated velocity against physical limits before publishing |
| **L4: Consumer defense** | Could downstream consumers have detected the bad data? | Slip detector checks cmd_vel reduction before declaring slip |

A robust fix addresses **L1 (prevent the error) AND L4 (survive if it happens anyway)**. If you only recommend L1, the system is still fragile to the next novel input that bypasses the clamp.

## Formatting Rules

- Use **tables** for structured data (timestamps, values, comparisons) — not prose
- Use **code blocks** for the fishbone diagram and causal chain
- Include **exact timestamps** (UTC) and **exact values** from the investigation — no approximations
- Every source code reference must include **file path and line number**
- The report must pass the same rubric it documents (self-validating)

## Example Filename

```
/home/viku/oks/issues/95672/RCA_NX-MINAMINO-001_oksbot27_error37.md
```
