---
ticket: 92604
site: htskob001
robot: amr07
date: 2026-03-30
incident_date: 2026-01-30
mode: deep
path: R
confidence: HIGH
priority: P1
squad: Sootballs Development
pipeline_version: v0.2.0
---

# RCA — Ticket 92604: PGS Null Pointer on Robot Traces → Empty Pick Guidance

## 1. Incident Summary

| Field | Value |
|-------|-------|
| **Ticket** | [92604](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/92604) |
| **Incident Date** | 2026-01-30 08:12 JST (2026-01-29T23:12:00Z UTC) |
| **Site** | LOGISTEED Kobe (htskob001) |
| **Robot / Component** | amr07 → ALL robots (Gen3 v3, 3.6.0-rc15) |
| **SW Version** | 3.6.0-rc15 |
| **Error** | PGS returns empty response — only "follow this robot" guidance, no pick instructions |
| **Root Cause** | Premature trace deletion on PGS request cancel/timeout → null pointer dereference in trace linking code → empty PGS response. Amplified by `prioritize_top_priority:true` config. |
| **Confidence** | HIGH |
| **Priority** | P1 — site-wide PGS failure affecting all robots |
| **Recovery** | Rolled back to 3.5.2-rc2 with L3 support |
| **Investigation Mode** | deep (local code checkout) |

## 2. Hypotheses

| ID | Hypothesis | I | C | E | ICE | Status |
|----|-----------|---|---|---|-----|--------|
| Ha | Null pointer in PGS robot trace → empty response → only "follow me" | 3 | 3 | 3 | 27 | **ACCEPTED** (ROOT CAUSE) |
| Hb | `prioritize_top_priority:true` forces solver to pair affected robots | 3 | 3 | 3 | 27 | **ACCEPTED** (CONTRIBUTING) |
| Hc | Pick locations outside aisle regions → PGS can't generate instructions | 2 | 2 | 1 | 4 | **PARTIALLY SUPPORTED** |
| Hd | GBC task dispatch stuck on specific robot | 2 | 1 | 1 | 2 | **ELIMINATED** |

## 3. Evidence

### 3.1 Loki — Robot Logs

⚠️ **DATA EXPIRED** — Loki retention ~30 days. Incident Jan 30 is 59 days old (current: Mar 30).
- Confirmed site labels exist: `{site="htskob001", deployment_name="amr07", hostname="amr07"}`
- Recent data (Mar 29) verified label structure: OTLP exporter, correct hostname mapping
- **Zero entries retrievable for incident window** (2026-01-29T23:02:00Z to 2026-01-29T23:22:00Z)

### 3.2 ADO Ticket Data

| Source | Finding | Tag |
|--------|---------|-----|
| #92604 description | PGS on amr07: only "follow this robot", no further PGS messages | [Ha] |
| #92604 RecoveryWay | Fix PR #5859: "protect null pointer access on robot traces" | [Ha] |
| #92604 IssueCause | "BUG? 1/31 customer reports other robots also affected" | [Ha][Hb] |
| Bug #92759 | "PGS is getting empty response" — Urgent, assigned Sriram Radhakrishna | [Ha] |
| Bug #92759 | Fix PRs: #5859, #5853; Fixed in 3.6.0-rc16 | [Ha] |
| #92694 Incident | "ALL robots: PGS 'ついてきてください' only, efficiency declining" | [Ha][Hb] |
| #92694 IssueCause | "3.6.0-rc15の新機能 prioritize_top_priority:true のため" | [Hb] |
| #92694 RecoveryWay | "Rolled back to 3.5.2-rc2; identified prioritize_top_priority:true as cause" | [Hb] |
| #92892 (amr11) | "PGS is only to follow this robot" — same pattern, from Jan 28 onwards | [Ha][Hb] |
| #92892 description | "Christian's fix (#5817) is merged but not included in any release version" | [Ha] |
| #92892 RecoveryWay | "2/4 map(aisle region) fix; rolled back to 3.5.2-rc2" | [Hc] |

### 3.3 Source Code (rr_sootballs → sootballs_pgs)

| File:Line | Finding | Tag |
|-----------|---------|-----|
| `pgs_robot.cpp:169-171` | `onReservationRequestRemoved()` calls `_robot_trace.reset()` — destroys trace pointer | [Ha] |
| `pgs_node.cpp:151` (pre-fix) | Cancel/timeout path calls `onReservationRequestRemoved()` — premature trace deletion | [Ha] |
| `pgs.cpp:310-330` (pre-fix) | `getRobotTrace()->setTag(...)` and `getRobotTrace()->context()` — no null checks | [Ha] |
| `pgs.cpp:252-257` | `prioritize_top_priority` with `TOP_PRIORITY_COST_WEIGHT = 3` — massive solver bias | [Hb] |
| Commit `376357a` (PR #5853/#5861) | "Check PgsRobot traces not nullptr" — null check defense added Feb 3, 2026 | [Ha] |
| Commit `2bd23bb` (PR #5817/#5825) | "Don't delete trace on request cancel" — root fix merged Dec 14, 2025 | [Ha] |

### 3.4 Site Config (sootballs_sites/sites/htskob001/master.yaml)

| Setting | Value (current) | Value (incident) | Tag |
|---------|----------------|-------------------|-----|
| `guide.prioritize_top_priority` | `false` | `true` (3.6.0-rc15 default) | [Hb] |
| `guide.starved_robot_timeout` | `300` | `300` | — |

### 3.5 Similar Tickets

| Ticket | Site | Robot | Date | Root Cause | Similarity |
|--------|------|-------|------|-----------|------------|
| 92694 | htskob001 | ALL | 2026-01-31 | prioritize_top_priority + PGS empty | HIGH |
| 92759 | htskob001 | amr07 | 2026-01-30 | PGS empty response (null trace) | HIGH |
| 92892 | htskob001 | amr11 | 2026-02-03 | PGS follow-only (null trace recurrence) | HIGH |

## 4. Causal Chain

```
1. Robot receives picking task → PGS request created
   └── Evidence: ADO #92604 description [Ha]

2. PGS request is cancelled or times out (normal operational event)
   └── Evidence: pgs_node.cpp:151 — cancel/timeout handler [Ha]

3. pgsRequestCallback() calls onReservationRequestRemoved(agent_id) (BUG)
   └── Evidence: pgs_node.cpp:151 (line removed in PR #5817) [Ha]

4. PgsRobot::onReservationRequestRemoved() calls _robot_trace.reset()
   └── Evidence: pgs_robot.cpp:170 — trace smart pointer destroyed → nullptr [Ha]

5. Next PGS run() cycle → reservation linking tries getRobotTrace()
   └── Evidence: pgs.cpp:310-330 [Ha]

6. Null pointer dereference on getRobotTrace()->setTag() / ->context()
   └── Evidence: pgs.cpp:310,317 (no null check before fix #5853) [Ha]

7. PGS crashes or returns empty response → only "follow this robot" guidance remains
   └── Evidence: Bug #92759 "PGS is getting empty response" [Ha]

8. prioritize_top_priority:true → solver always pairs picker with affected robot
   └── Evidence: pgs.cpp:252-257, cost = -(3 × max_cost) [Hb]

9. Picker stuck seeing only "follow me" — no pick location instructions
   └── Evidence: ADO #92604, #92694, #92892 — all confirm same symptom [Ha][Hb]

10. Scope escalates: cancelled requests accumulate → ALL robots affected
    └── Evidence: #92694 "全号機" (all robots), #92892 "複数台" (multiple) [Ha][Hb]
```

## 5. Five Whys

| # | Why? | Answer |
|---|------|--------|
| 1 | Why did PGS show only "follow me" with no pick instructions? | PGS returned an empty response — no pick location data was generated |
| 2 | Why was the PGS response empty? | Null pointer dereference when accessing `getRobotTrace()` → crash in trace linking code |
| 3 | Why was `getRobotTrace()` null? | `_robot_trace.reset()` was called in `onReservationRequestRemoved()`, destroying the trace |
| 4 | Why was `onReservationRequestRemoved()` called prematurely? | The PGS request cancel/timeout handler in `pgs_node.cpp` incorrectly called it (BUG — fixed in PR #5817 but not included in 3.6.0-rc15) |
| 5 | Why wasn't the fix (#5817) in the release? | **PR #5817 was merged to devel (Dec 14, 2025) but not cherry-picked to the 3.6.0-rc15 release branch** |

## 6. Fishbone Diagram

```
                    PGS Empty Response → Only "Follow Me"
                                │
    ┌──────────────┬────────────┼────────────┬──────────────┐
    │              │            │            │              │
 Software     Lifecycle    Tracing       Release       Config
    │              │            │            │              │
 pgs.cpp       cancel/     _robot_     Fix #5817    prioritize_
 null deref    timeout      trace      not in       top_priority
 at L310-330   handler      .reset()   3.6.0-rc15   :true
 [Ha]          calls        destroys   [Ha]         amplifies
               remove()     pointer                  empty PGS
               [Ha]         [Ha]                     [Hb]
                                                     │
                                                  aisle region
                                                  mismatch
                                                  [Hc]
```

## 7. Hypothesis Resolution

| ID | Hypothesis | Supporting | Contradicting | Absent | Verdict | Confidence |
|----|-----------|-----------|---------------|--------|---------|------------|
| Ha | Null pointer in PGS trace → empty response | Code (3 files), ADO (4 tickets), Git (3 PRs) | None | Loki, Tempo (expired), Slack (unconfigured) | **ACCEPTED** | HIGH |
| Hb | prioritize_top_priority amplifies issue | Code (pgs.cpp:252), Config (master.yaml), ADO (#92694, #92892) | None | Loki | **ACCEPTED (contributing)** | HIGH |
| Hc | Pick locations outside aisle regions | ADO (#92694 mention, #92892 map fix) | Not root cause — PGS fails even with correct aisle config | Loki, rosbags | **PARTIALLY SUPPORTED** | MEDIUM |
| Hd | GBC task dispatch stuck | None | ADO evidence points to PGS, not GBC dispatch | Loki | **ELIMINATED** | — |

**Outcome:** Dual root cause — software bug (Ha: null pointer) + configuration interaction (Hb: prioritize_top_priority)
**Confidence:** HIGH — 4 converging evidence sources, 3 independent fix PRs, engineering team validation

## 8. Recommendations

### Defense-in-Depth

| Layer | Action | Status |
|-------|--------|--------|
| **L1 — Immediate** | Rolled back to 3.5.2-rc2 | ✅ Done |
| **L1 — Immediate** | Set `prioritize_top_priority: false` in site config | ✅ Done |
| **L2 — Fix** | PR #5817: Don't delete trace on request cancel (root fix) | ✅ Merged (devel, Dec 2025) |
| **L2 — Fix** | PR #5853/#5861: Null check defense in pgs.cpp | ✅ Merged + cherry-picked (Feb 2026) |
| **L2 — Fix** | PR #5859: Additional null pointer protection | ✅ Merged |
| **L3 — Structural** | Upgrade to 3.6.0-rc16 which includes all fixes | Pending deployment |
| **L3 — Structural** | Add unit tests for PGS with cancelled/timed-out requests | Recommended |
| **L4 — Monitoring** | Add Grafana alert for PGS empty response rate > threshold | Recommended |
| **L4 — Monitoring** | Add ROS WARN log for null trace access (added in #5853) | ✅ In code |

### Aisle Region Fix
- Map aisle region correction applied on 2/4 (#92892 recovery)
- Verify all pick locations are within aisle regions at htskob001

## 9. Evidence Gaps

| Gap | Impact on Confidence | Mitigation |
|-----|---------------------|------------|
| Loki logs expired (retention ~30 days) | Cannot verify exact error timestamps or frequency at incident time | Used ADO ticket timeline + code trace as primary evidence |
| Tempo traces expired | Cannot verify PGS span behavior during incident | Relied on code path analysis |
| Slack thread unavailable | Cannot verify engineer discussion details | Used ADO comments + IssueCause/RecoveryWay fields |
| No rosbag data | Cannot verify on-robot PGS message content | Used ADO description of symptom |

## 10. RCA Quality Rubric

| # | Criterion | Result | Evidence |
|---|-----------|--------|----------|
| 1 | Data Grounding | PARTIAL | Loki/Tempo expired; grounded in ADO (4 tickets), code (3 files), config (1 site) |
| 2 | Code Traceability | PASS | `pgs_robot.cpp:170`, `pgs_node.cpp:151`, `pgs.cpp:252,310,317` — exact file:line |
| 3 | Depth of Reasoning | PASS | 10-step causal chain, 5 Whys, 4 hypotheses (2 accepted, 1 partial, 1 eliminated) |
| 4 | Completeness | PARTIAL | Missing Loki/Tempo/Slack evidence due to data expiry and config; 4/7 evidence categories available |

## 11. Data Sources

| Source | Tool / Method | Entries / Result |
|--------|--------------|-----------------|
| ADO #92604 | `wit_get_work_item` | Parent ticket — full metadata |
| ADO #92759 | `wit_get_work_item` | Bug — fix PRs, assigned squad |
| ADO #92694 | `wit_get_work_item` | Child — fleet-wide escalation |
| ADO #92892 | `wit_get_work_item` | Related — amr11 recurrence |
| Loki | `query_loki_stats` / `query_loki_logs` | 0 entries (expired) |
| GitHub (local) | `git show 376357a` | PR #5853 null check fix diff |
| GitHub (local) | `git show 2bd23bb` | PR #5817 trace deletion fix diff |
| Site config | `sootballs_sites/sites/htskob001/master.yaml` | `prioritize_top_priority: false` |
| Source code | `sootballs_pgs/src/pgs.cpp` (619 lines) | Assignment solver, trace linking |
| Source code | `sootballs_pgs/src/pgs_robot.cpp:169-171` | Trace reset function |
| Source code | `sootballs_pgs/src/pgs_node.cpp` | Request callback — premature removal |

## 12. Pattern Match

| Ticket | Site | Robot | Root Cause | Classification |
|--------|------|-------|-----------|----------------|
| 92694 | htskob001 | ALL | prioritize_top_priority + PGS null trace | PGS/Config interaction |
| 92759 | htskob001 | amr07 | PGS empty response (null pointer) | PGS software bug |
| 92892 | htskob001 | amr11 | PGS follow-only (same root cause) | PGS software bug |
| **92604** | **htskob001** | **amr07→ALL** | **Null trace + prioritize_top_priority** | **PGS software bug + config** |

**Structural observation:** This is a cluster of 4 tickets spanning 5 days (Jan 28 – Feb 3) at a single site, all caused by the same dual root cause. The fix existed in devel (#5817, Dec 2025) but was not included in the release branch (3.6.0-rc15), allowing the bug to ship. The defensive null check (#5853) was added reactively after the production incident. This indicates a **release management gap** — critical fixes merged to devel without cherry-pick tracking to the release branch.
