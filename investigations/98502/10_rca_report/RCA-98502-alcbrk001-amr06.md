# RCA-98502 — AMCL Localization Failure at Alcon Baraki (alcbrk001) — AMR6

## Summary

| Field | Value |
|-------|-------|
| **Ticket** | [#98502](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/98502) |
| **Site** | Alcon Baraki (`alcbrk001`) |
| **Robot** | AMR6 (hostname: `amr06`, Gen3 v3) |
| **SW Version** | 3.5.1 |
| **Incident Time** | 2026-03-30 15:41 JST (06:41 UTC) |
| **Domain** | Robot (Navigation / Localization) |
| **Confidence** | HIGH |
| **Priority** | P3 |
| **Classification** | Site Configuration / Environmental — NOT a software bug |
| **Evidence Categories** | Grafana Loki ✓ Rosbag ✓ Code Trace ✓ Slack ✓ Similar Tickets ✓ (5 of 6) |

## Problem Summary

AMR6 at Alcon Baraki became immobile at 15:41 JST after AMCL localization repeatedly failed, triggering automatic recovery that required manual operator re-localization. The operator set an incorrect pose (~5m from true position), causing the robot to navigate toward the wrong warehouse area. Path planning exhausted all recovery options and navigation was aborted. GBC detected immobility and re-routed the robot.

A second robot (AMR5, ticket #98495) experienced the identical failure at the same site approximately 2 hours earlier, confirming a systemic site-level issue.

## Findings

### Anomalous Window: 06:09 – 06:44 UTC (15:09 – 15:44 JST)

**Loki Log Timeline:**

| Time (JST) | Host | Level | Event |
|------------|------|-------|-------|
| 15:09:37 | amr06 | ERROR | First "rr_amcl: Max jump detection reached" |
| 15:09:40 – 15:14:10 | amr06 | ERROR | 12x AMCL max jump detection errors (5 min) |
| 15:14:18 | amr06 | WARN | PoseValidityTracker triggers localization recovery |
| 15:14:18 | amr06 | INFO | HandleRoute terminate → WaitForJob. Robot at (1.409, 12.215) |
| 15:24:52 | amr06 | INFO | ManualLocalization entered — AMCL RESET_WAIT_FOR_MANUAL_INPUT |
| 15:25:37 | amr06 | WARN | "Initial pose not set yet" (repeated) |
| ~15:37:00 | amr06 | INFO | Navigation resumes. Robot now at (5.3-5.7, 16.8-17.0) — wrong area |
| 15:37 – 15:40 | amr06 | WARN | Multiple nav cancellations, angle errors 82-166°, distance errors 2.9-5.2m |
| 15:40:35 | amr06 | ERROR | Error 56 (No path found), Error 55 (Blocked goal) |
| 15:44:11 | amr06 | ERROR | DWA "No reachable goal" (3x), all recovery behaviors exhausted |
| 15:44:13 | amr06 | ERROR | Navigation ABORTED — report_obstacle: "no obstacles found (code 150)" |
| 15:44:13 | gbc | WARN | Agent 6 Immobile (4x), cancel, re-route |
| 15:44:17 | gbc | INFO | New route dispatched — robot at (6.995, 12.576) |

**Slack Operational Context:**
- Engineer U0876QP5G9L posted detailed log analysis: AR marker jumps (1.23-1.48m, exceeding 1m threshold) preceded AMCL max jump detection
- Engineer U09AT5UHJ10: "due to having more white area the amr is detecting something which gives more confidence due this amr jumps/drifts" — same root cause as AMR5 (#98495)
- Engineer U09AT5UHJ10: "FYI: ar marker is not issue" — marker jumps are a symptom of localization drift, not hardware failure

## Root Cause Chain

### Rosbag Evidence (rosout — extracted by engineer before bag expiry)

The original rosbag archive (`amr06-alc-brk-001-2026_03_30_15_15_02-2026_03_30_16_00_02.tar.xz`) is no longer available from Rapyuta console (file upload expired). Engineer U0876QP5G9L extracted rosout data before expiry. Key sub-second findings:

| Time (JST) | Severity | Node | Event |
|------------|----------|------|-------|
| 15:40:48.112 | WARN | rr_ar_pipeline_detector | Marker jump 1.476m (threshold: 1m) — skipped |
| 15:40:48.174 | WARN | rr_ar_pipeline_detector | Marker jump 1.304m — skipped |
| 15:40:48.302 | WARN | rr_ar_pipeline_detector | Marker jumps 1.230m, 1.392m — skipped |
| 15:40:48.312 | ERROR | rr_amcl | **Max jump detection reached** |
| 15:40:48.501–638 | WARN | rr_ar_pipeline_detector | Further jumps: 1.242m, 1.310m — skipped |
| 15:40:49.961 | WARN | lbc.syncUpdate | **Lost localization** |
| 15:40:50.122 | INFO | lbc.syncUpdate | Recovered localization (brief — 161ms) |
| 15:40:50.979 | WARN | lbc.syncUpdate | **Lost localization again** |
| 15:40:50.994 | INFO | navigate | Cancel nav — pose: (1.639, 12.137), goal: (4.425, 14.025), distance: 3.37m, angle error: -156.8° |
| 15:40:58.054 | ERROR | dwa_local_planner | No reachable goal found |
| 15:40:58.205 | ERROR | PathPlanner | Failed to find valid path to any of 6 checkpoints |

**Rosbag adds detail not available in Loki:** exact pose coordinates at navigation cancel `(1.639, 12.137)` vs goal `(4.425, 14.025)`, angle error `-156.8°`, and observation of ghost costmap artifacts in RViz.

**Ghost costmap note:** Engineer U0876QP5G9L observed phantom obstacles in RViz costmap during incident, which may have compounded the path planning failures.

`Incomplete 3D mapping at alcbrk001 → "white areas" on 2D occupancy grid`
→ Laser sensor (40% weight) gets poor matches in unmapped areas
→ AR marker pipeline detects "Huge marker jump" (1.23-1.48m > 1m threshold)
→ Repeated marker rejections → global sensor covariance exceeds `thresh_localization_max_jump²`
→ `amcl_ros_interface.cpp::loop()` → `ROS_ERROR("Max jump detection reached")` → publishes **`QUALITY_NOT_LOCALIZED`**
→ `PoseValidityTracker` (rr_lbc) detects invalid quality → fires localization recovery
→ `changeLocalizationCb(RESET_WAIT_FOR_MANUAL_INPUT)` → clears pose, disables global sensor auto-init
→ Operator sets manual pose **incorrectly** — robot placed at (5.3-5.7, 16.8-17.0) instead of true (~1.4, 12.2)
→ Navigation to wrong warehouse area → Error 55/56 + DWA failures → all recovery exhausted
→ **Navigation ABORTED** → GBC marks Agent 6 Immobile → re-route

## Root Cause

**Environmental: incomplete 3D mapping at site alcbrk001.** The site has not completed 3D scanning, leaving large "white areas" on the 2D occupancy grid where the AMCL particle filter can get false high-confidence matches. Combined with movable carts placed in non-fuzzy zones, both the laser sensor (40% weight) and AR marker pipeline (60% weight) become unreliable in these areas. This is the same root cause that affected AMR5 two hours earlier (#98495).

**This is NOT a software bug.** All AMCL protection mechanisms (max jump detection, PoseValidityTracker, manual re-localization handoff) operated correctly as designed. The system correctly detected localization instability and handed control to the operator. The operator's incorrect manual re-localization amplified the impact.

**Key code references:**
- Max jump detection: `rr_amcl/src/ros/amcl_ros_interface.cpp` → `AmclRosInterface::loop()` in `rapyuta-robotics/rr_localization`
- AMCL reset: `AmclRosInterface::changeLocalizationCb()` — `RESET_WAIT_FOR_MANUAL_INPUT` path
- Site config: `sites/alcbrk001/rio/values.yaml` in `rapyuta-robotics/sootballs_sites` — **no AMCL overrides** (uses template defaults)
- Template defaults: `resample_position_std_dev: 0.1`, `resample_angular_std_dev: 0.05` — already at recommended values

## Affected Component

**AMCL Localization** (`rr_localization`) — operated correctly but exceeded by environmental conditions.

**AR Marker Pipeline** (`rr_ar_pipeline_detector`) — correctly rejected large jumps.

**Site 3D Mapping Configuration** — the actual deficiency.

## Error Volume

| Metric | Incident Window (15:09-15:44 JST) | Expected Normal |
|--------|-----------------------------------|-----------------|
| AMCL max jump errors | 12 | 0 |
| Path planning failures (Error 55/56) | Multiple | 0 |
| DWA "No reachable goal" | 3 | 0 |
| GBC Immobile detections | 4 | 0 |

## Recommended Squad

**Customer Success / Site Operations** — root cause is environmental (incomplete 3D mapping) requiring on-site remediation, not software development.

**Secondary: Navigation (Localization)** — if AMCL parameter tuning is considered as short-term mitigation.

## Recommended Actions

| # | Action | Owner | Timeline |
|---|--------|-------|----------|
| 1 | Complete 3D mapping at alcbrk001 | Site Operations / Customer | Short-term |
| 2 | Move movable carts to fuzzy zones | Site Operations | Immediate |
| 3 | Retrain operators on manual re-localization procedure | Site Operations | Immediate |
| 4 | Consider adding AR markers in poorly-mapped areas | Site Operations | Long-term |
| 5 | Monitor with `{site="alcbrk001"} \|~ "Max jump detection reached"` | Support | Ongoing |

## Related Work Items

- [#98495](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/98495): AMR5 delocalized at alcbrk001 — same root cause, same day, 2 hours earlier
- [#95699](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/95699): AMCL Max jump → grey area at mncyok001 — identical symptom chain, different root cause (param misconfiguration)

## Alternatives Eliminated

| Hypothesis | Status | Evidence |
|------------|--------|----------|
| AMCL resample params misconfigured | ELIMINATED | alcbrk001 uses template defaults (0.1, 0.05) — already at recommended values |
| AR marker hardware failure | ELIMINATED | Engineer confirmed "ar marker is not issue" — jumps are symptom, not cause |
| Software regression in rr_localization | ELIMINATED | All protection mechanisms worked as designed in SW 3.5.1 |
| WiFi/network causing sensor data loss | ELIMINATED | Sensor data present in logs (being rejected for jumps, not missing) |

---
*Report generated by ADO Issue Analyzer — Investigation 98502*
