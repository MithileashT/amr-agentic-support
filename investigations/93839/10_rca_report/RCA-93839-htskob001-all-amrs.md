# RCA Report — Ticket 93839
## PGS Premature Assignment: Pickers Arrive Before AMRs at Pick Spots
### LOGISTEED Kobe (htskob001) — 2026-02-13

---

## Executive Summary

| Field | Value |
|-------|-------|
| Ticket | [93839](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/93839) |
| Site | LOGISTEED Kobe (`htskob001`) |
| Robots | All AMRs (41 active, no specific AMR recorded) |
| SW Version | 3.5.2-rc2 |
| Incident Date | 2026-02-13 ~11:00 JST |
| Domain | Robot (PGS/ALICA) |
| Priority | Medium |
| State | Closed (2026-03-05) |
| Investigation Mode | Deep (`--full`) |
| Confidence | **HIGH (0.85)** |
| Assigned Squad | Sootball Solution |

**One-line RCA:** Duplicate PGS guide display bug in `servicing_tracker.cpp` (Bug 94072 / PR #5705) caused pickers to follow erroneously repeated "Proceed" screens pointing to AMRs still traveling to their pick spots, resulting in pickers arriving before AMRs.

---

## Incident Description

Pickers at LOGISTEED Kobe reported that after completing a pick and following PGS (Picker Guiding System) instructions to the next location, they were assigned to AMRs that had not yet arrived at the pick spot. Pickers arrived at the designated location before the AMR, causing idle waiting time.

The issue was reported on 2026-02-13 around 11:00 JST, occurring on "various robots" (no specific AMR recorded). The customer noted this "previously didn't happen." The issue recurred on 2/16, then was not observed after 2/24. Ticket closed 3/5 without specific root cause identification.

---

## Root Cause

### Primary: Duplicate PGS Guide Display (Bug 94072, PR #5705)

**File:** `lbc_bridge/sootballs_alica_base/src/servicing_tracker.cpp`
**Function:** `ServicingTracker::markGuideReceived()`

When a picker acknowledges a PGS guide ("Proceed"), `markGuideReceived()` is called. In 3.5.2-rc2, this function does NOT set `_is_navigating = true`:

```cpp
// BEFORE FIX (3.5.2-rc2):
void ServicingTracker::markGuideReceived() {
    _human_expected_nearby = false;
    // _is_navigating NOT set!
    abortGuideTimer(lock);
}

// AFTER FIX (PR #5705, in 3.6.0):
void ServicingTracker::markGuideReceived() {
    _human_expected_nearby = false;
    _is_navigating = true;  // ← FIX
    abortGuideTimer(lock);
}
```

**Mechanism:**
1. Picker finishes pick → AMR transitions to next task
2. PGS solver assigns picker to AMR-B (at pick spot PP1-12-04)
3. "Proceed" displayed → picker taps → `markGuideReceived()` called
4. `_is_navigating` stays `false` (bug)
5. Robot enters passive path navigation
6. System detects `_is_navigating == false` → re-displays guide
7. New PGS solver result may now point to AMR-C (different robot, at PP1-13-04)
8. Duplicate "Proceed" displayed for AMR-C
9. If AMR-C is still traveling to PP1-13-04 → picker arrives first → waiting

**Evidence from same day (Bug 94072):**
- AMR09 at 09:35: Proceed to PP1-12-04, then re-displayed for PP1-13-04
- AMR08 at 10:39: Proceed to PP1-57-06, then re-displayed for PP1-61-07
- Ticket 93839 at ~11:00: "Various robots" — picker assigned to still-traveling AMR

Three Slack messages filed sequentially within 6 minutes at ~12:50 JST. ADO IDs 93837, 93838, 93839 are consecutive with Bug 94072's children — same filing session.

### Contributing Factors

1. **Optimistic Robot Arrival Time Estimation**
   - Robot arrival params: `a0=7.39, a1=1.516` (effective speed ~0.66 m/s)
   - In a 41-robot congested warehouse, actual speed likely lower
   - Underestimated travel time → reduced picker wait penalty → suboptimal assignments

2. **No Hard Cutoff in PGS Solver Cost Function**
   - `pgs.cpp:getCost()` uses `picker_waiting_cost_factor: 0.999`
   - Properly penalizes picker wait time at ~1:1 ratio
   - But no absolute threshold (e.g., "reject if robot > 60s from arrival")
   - In high-demand moments with all robots traveling, solver picks the "least bad" option

3. **Transient "Messages Not Synced" State**
   - During route transitions, NavStatus destination briefly mismatches PGS request
   - `isSynced()` check blocks updates → solver uses slightly stale data
   - Generally protective (prevents wrong assignments), but creates brief windows of uncertainty

---

## Evidence Chain

| # | Source | Finding | Confidence |
|---|--------|---------|------------|
| 1 | ADO 93839 | Picker assigned to traveling AMR, 2026-02-13 ~11:00 JST, htskob001 | FACTUAL |
| 2 | ADO 94072 | Same day (Feb 13), AMR08+AMR09 double Proceed display, SW 3.5.2-rc2 | FACTUAL |
| 3 | ADO 94358 | Follow-up Feb 18: "AMR not at PGS location, other AMRs stopped nearby" | FACTUAL |
| 4 | Code trace | `servicing_tracker.cpp:markGuideReceived()` missing `_is_navigating = true` | FACTUAL |
| 5 | PR #5705 | Fix merged Oct 9, 2025 to devel; in 3.6.0 but NOT 3.5.2-rc2 | FACTUAL |
| 6 | Loki (current) | "serviced without reservation" events: 4 per 34h, still occurring on 3.5.2-rc2 | FACTUAL |
| 7 | Loki (current) | "Messages not synced" warnings: 10+ per 2h, frequent on htskob001 | FACTUAL |
| 8 | ADO 97433 | SW update to 3.6.0 planned April 7-10, includes PR #5705 + config changes | FACTUAL |
| 9 | Loki (incident) | EXPIRED — 45 days old, ~31 day retention | GAP |

---

## Evidence Gaps

| Gap | Impact | Mitigation |
|-----|--------|------------|
| Loki logs expired for incident date (Feb 13) | Cannot confirm exact PGS log sequence at incident time | Used current behavior sampling (same SW version) + code trace |
| No specific robot ID recorded | Cannot trace individual AMR's PGS state machine | Cross-referenced with Bug 94072 which has AMR08/AMR09 detail |
| Slack MCP not configured | Cannot read Slack thread context | Slack URLs recorded in tickets |
| GitHub private repo inaccessible | Cannot search for additional PRs online | Used local repo checkout (devel branch) |

---

## Related Tickets

| Ticket | Relevance | Relationship |
|--------|-----------|-------------|
| [94072](https://dev.azure.com/rapyuta-robotics/AMR/_workitems/edit/94072) | CRITICAL | Same bug, same day, duplicate Proceed display. Fix: PR #5705 |
| [94358](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/94358) | CRITICAL | Same symptom, 5 days later. AMR11. Follow-up inquiry |
| [92571](https://dev.azure.com/rapyuta-robotics/AMR/_workitems/edit/92571) | HIGH | PGS after loading, wrong guide timing. Related to 94072 |
| [92604](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/92604) | HIGH | PGS null pointer (different root cause). Same site. Previously investigated |
| [92759](https://dev.azure.com/rapyuta-robotics/sootballs/_workitems/edit/92759) | HIGH | Bug ticket for 92604's null pointer fix |
| [92515](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/92515) | MODERATE | PGS instruction at wrong time, SW update test |
| [92691](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/92691) | MODERATE | PGS single-AMR bias |
| [92694](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/92694) | MODERATE | PGS recurrence of single-AMR assignment |
| [97433](https://dev.azure.com/rapyuta-robotics/sootballs/_workitems/edit/97433) | CONTEXT | SW update plan: 3.5.2-rc2 → 3.6.0 (April 7-10) |
| [81871](https://dev.azure.com/rapyuta-robotics/AMR/_workitems/edit/81871) | CONTEXT | Long-standing: PGS multiple locations after pick |

---

## PGS Code Architecture Reference

```
pgs_node.cpp (ROS Node)
├── onAgentStatus() → makeAgent() + forwardRequestIfSynced()
├── forwardRequestIfSynced()
│   ├── isSynced() check [converter_utils.cpp]
│   ├── extractRouteInfo()
│   ├── onAgentUpdate() → onInfoUpdate() [pgs_robot.cpp]
│   └── run() [pgs.cpp — solver]
│
pgs.cpp (Solver)
├── run()
│   ├── Collect working_robots[] (needsWorkingReservation)
│   ├── Collect guiding_robots[] (needsGuidingReservation)
│   ├── getCost() per pair
│   │   ├── getPickerWalkingDistance()
│   │   ├── getPickerArrivalTime()
│   │   └── getRobotTimeToArrive() → getRobotGraphDistance()
│   ├── Apply cost modifiers (trailing, unloading, starved, top_priority)
│   └── SimpleLinearSumAssignment.Solve() → assignments
│
servicing_tracker.cpp (ALICA Behavior) ← BUG LOCATION
├── markGuideReceived()
│   └── _is_navigating = true [MISSING in 3.5.2-rc2]
└── On next navigation → re-checks _is_navigating → re-displays guide if false
```

---

## Resolution

### Immediate Action: None Required
Ticket is CLOSED. Customer confirmed issue stopped occurring by 2/24.

### Long-term Fix: SW Update 3.6.0 (Ticket 97433, April 7-10)
1. **PR #5705** — Fixes duplicate guide display (PRIMARY fix for 93839)
2. **PR #5817/5853/5861** — Fixes null pointer in PGS trace linking (92604 class)
3. **Config: `starved_robot_timeout: 0`** — Disables starved robot priority bonus
4. **Config: `prioritize_top_priority: false`** — Already set (no change)

### Additional Recommendations
1. **Add hard cutoff in `getCost()`** — Reject assignments where `picker_wait_time > threshold` (e.g., 45s)
2. **Calibrate robot arrival params** — `a1=1.516` assumes 0.66 m/s; measure actual speed at htskob001 with 41-robot congestion
3. **Post-update monitoring** — Track "serviced without reservation" rate after 3.6.0 deployment to verify fix effectiveness

---

## Loki Queries for Future Monitoring

```logql
# PGS assignment mis-matches
{site="htskob001", deployment_name="gbc"} |~ "serviced without reservation"

# PGS sync warnings (destination mismatch)
{site="htskob001", deployment_name="gbc"} |~ "not synced.*too far from PGS"

# PGS solver failures
{site="htskob001", deployment_name="gbc"} |~ "PGS RUN failed"

# Starved robot prioritization
{site="htskob001", deployment_name="gbc"} |~ "starved robot.*prioritized"
```

---

*Investigation completed: 2026-03-30*
*Investigator: AI Pipeline (10-phase deep investigation)*
*Investigation artifacts: `investigations/93839/`*
