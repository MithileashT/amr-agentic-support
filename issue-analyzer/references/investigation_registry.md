# Investigation Registry

Completed investigations for cross-reference during Phase 2 (similarity search) and Phase 8 (hypothesis formulation).

---

## Quick Lookup

| Ticket | Site | Robot/Component | Error | Root Cause | Confidence | Priority | Mode |
|--------|------|-----------------|-------|-----------|------------|----------|------|
| [96902](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/96902) | skourw001 | fleet (6 AMRs) | Charging state 0% | WiFi → charging goal LOST → stale battery state | MEDIUM | P2 | Scout |
| [97251](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/97251) | isdsig001 | amr21 | PLANNER_BLOCKED_GOAL | Localization drift → goal cell collision at charging dock | MEDIUM | — | Scout |
| [97294](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/97294) | stlnwt001 | amr01 | BARCODE_TOPIC_CRITICAL | Industrial USB-HUB incompatible with barcode scanner | MEDIUM | P3 | Deep |
| [97635](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/97635) | hlcksg001 | agents 2, 19 | TASK_RECOVERY_LOCATION_VALIDATION_FAILURE (2002) | Map ID renumbered 0→1 during deployment; GBC hardcodes map_id=0 | HIGH | P2 | Deep |
| [95699](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/95699) | mncyok001 | amr01 | AMCL Max jump → Lost localization → grey area | AMCL resampling std_dev too wide for open-space area | HIGH | P2 | Deep |
| [92604](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/92604) | htskob001 | amr07 → ALL | PGS empty response ("follow me" only) | Null pointer in trace linking + prioritize_top_prio222 videos

651,562,077 rity config | HIGH | P1 | Deep |
| [93839](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/93839) | htskob001 | ALL | PGS premature assignment (picker arrives before AMR) | Duplicate guide display bug (`_is_navigating` flag, PR #5705) + optimistic arrival time estimation | HIGH | P2-Medium | Deep |

---

## Investigations

### 96902 — WiFi → Charging State Corruption (skourw001 / fleet)

| Field | Value |
|-------|-------|
| Date | 2026-03-14 |
| Site | SENKO Urawa PD Center (`skourw001`) |
| Robots | AMR5, AMR9, AMR10, AMR11, AMR14, AMR15 |
| SW | 3.5.2-rc2 |
| Domain | robot (Charging) |
| Mode | Scout |
| Priority | P2 |
| Squad | Mechatronics (primary), Systems (secondary) |
| RCA | `investigations/96902/10_rca_report/RCA-96902-skourw001-fleet.md` |

**Root Cause:** WiFi instability → charging task goal LOST → battery state corruption. 6 robots showed 0% battery on startup, restarts read 100% from hardware.

**Key Loki Queries:**
```logql
{site="skourw001", deployment_name="wlan-timeout-detector"}
{site="skourw001", deployment_name="gbc"} |~ "FleetAvailabilitySolver"
{site="skourw001", deployment_name="auth"}
```

**Evidence Gaps:** Raw Loki log content unavailable (time range param bug), Prometheus JP returns HTTP 500, no robot device logs in central Loki, GitHub private repos inaccessible, Slack MCP not configured.

---

### 97251 — PLANNER_BLOCKED_GOAL at Charging Dock (isdsig001 / amr21)

| Field | Value |
|-------|-------|
| Date | 2026-03-17 |
| Site | Ishida Shiga (`isdsig001`) |
| Robot | amr21 (Gen3 v3, spare) |
| SW | 3.6.0 |
| Domain | robot (Navigation/Localization) |
| Mode | Scout |
| Confidence | MEDIUM |
| Squad | — |
| RCA | `investigations/97251/10_rca_report/RCA-97251-isdsig001-amr21.md` |

**Root Cause:** AMCL localization drift (~0.2–0.5m) on spare robot shifts goal projection onto occupied costmap cell at tight-clearance charging dock. `smac_planner_hybrid.cpp:getPath()` → `inCollision()` returns BLOCKED_GOAL before A* runs. Recovery clears costmap but not localization → repeated failure. Manual re-localization resolved.

**Key Loki Queries:**
```logql
{site="isdsig001"} |~ "amr21"
{site="isdsig001"} |~ "smac_planner|BLOCKED_GOAL|Error 55"
{site="isdsig001"} |~ "spot_51|spot_allocator"
```

**Code Trace:** `smac_planner_hybrid.cpp` → `getPath()` → `_collision_checker->inCollision()` at goal cell. `ReportObstacleRecovery` checks path, not goal cell — explains "no obstacles" paradox.

**Similar Tickets:** 78269 (rupinz001, narrow charging area), 85412 (adtsns001, picker blocking path).

---

### 97294 — BARCODE_TOPIC_CRITICAL (stlnwt001 / amr01)

| Field | Value |
|-------|-------|
| Date | 2026-03-18 |
| Site | SBS Toshiba Logistics Niwatoko (`stlnwt001`) |
| Robot | AMR01 (Gen3 v3) |
| SW | 3.1.6 |
| Domain | robot (Hardware_Scanner) |
| Mode | Deep (`--full`) |
| Priority | P3 |
| Squad | Hardware / Onsite Support |
| RCA | `investigations/97294/10_rca_report/RCA-97294-stlnwt001-amr01.md` |

**Root Cause:** Industrial USB-HUB incompatible with barcode scanner — scanner loses USB enumeration through hub, cannot reconnect even after power cycle. `autosuspend: -1` contributing factor.

**Key Loki Queries:**
```logql
{site="stlnwt001", deployment_name="amr01"} |~ "Barcode Reader Disconnected"
{site="stlnwt001", deployment_name="gbc"} |~ "Agent 1"
{site="stlnwt001", deployment_name="journald", hostname="amr01"} |~ "usb|hub|disconnect"
```

**Similar Tickets:** 94472, 95469, 89981, 89980, 60004, 22651, 22157 — all BARCODE_TOPIC_CRITICAL. Common fix: USB-HUB/cable replacement.

**Evidence Gaps:** Slack MCP not configured, GitHub private repos inaccessible, USB kernel dmesg not in Loki.

---

### 97635 — TASK_RECOVERY_LOCATION_VALIDATION_FAILURE (hlcksg001 / agents 2, 19)

| Field | Value |
|-------|-------|
| Date | 2026-03-30 |
| Site | Honda Logicom Kasugai (`hlcksg001`) |
| Robots | Agent 2, Agent 19 (of 20 total AMRs) |
| SW | 3.6.0-rc10 |
| Domain | robot (GBC/Deployment) |
| Mode | Deep (`--full`) |
| Confidence | HIGH (0.90) |
| Priority | P2 |
| Squad | GBC / Deployment |
| RCA | `investigations/97635/10_rca_report/RCA-97635-hlcksg001-agents2-19.md` |

**Root Cause:** Map ID renumbered 0→1 during deployment; `route_manager.cpp:222` hardcodes `map_id=0` default for new agents → GET /v1/map/0/layer/localization → 404 → graph never initializes → agents with pre-update active tasks stuck in infinite recovery loop. Contributing: `task_recovery_timeout=999999999` (~31.7 years).

**Key Loki Queries:**
```logql
{site="hlcksg001", deployment_name="gbc"} |~ "waiting for task recovery|Map.*still waiting|route_manager"
{site="hlcksg001", deployment_name="gwm"} |~ "map/upload|map/0|404"
{site="hlcksg001", deployment_name="gbc"} |~ "agent 2|agent 19|LBC code 25"
```

**Code Trace:** `route_manager.cpp:222` (hardcoded map_id=0), `agent_item.cpp:226-233` (waiting loop), `task_recovery_handler.cpp:113-119` (recovery check).

**Evidence Gaps:** Slack MCP not configured, ADO code search 401, Error 2002 is state-based (never explicitly logged).

---

### 95699 — AMCL Localization Jump → Grey Area Entry (mncyok001 / amr01)

| Field | Value |
|-------|-------|
| Date | 2026-03-30 |
| Site | Makunika Yokohama (`mncyok001`) |
| Robot | amr01 (Gen3 v3) |
| SW | 3.5.0 |
| Domain | robot (Navigation/Localization) |
| Mode | Deep (`--full`) |
| Confidence | HIGH |
| Priority | P2 |
| Squad | Navigation (Localization) |
| RCA | `investigations/95699/10_rca_report/RCA-95699-mncyok001-amr01.md` |

**Root Cause:** AMCL particle filter resampling std_dev too wide (0.21 position, 0.16 angular) for open-space warehouse area with few static lidar features → localization jump → recovered to wrong pose (~30m off) → robot navigated into grey area.

**Key Loki Queries:**
```logql
{site="mncyok001", deployment_name="amr01"} |~ "rr_amcl|Max jump|Lost localization|Recovered localization"
{site="mncyok001", deployment_name="amr01"} |~ "LocalizationTracker|DWA|No valid command"
{site="mncyok001", deployment_name="gwm"} |~ "agent_tasks"
```

**Code Trace:** `rr_localization` — PRs #403 (devel), #404 (release/2.1). Fix: `resample_position_std_dev: 0.21→0.1`, `resample_angular_std_dev: 0.16→0.05`.

**Similar Tickets:** 96113 (mncyok001, amr02, same day+1, same root cause), 60064 (ysddkk001, map/grey area mismatch).

---

### 92604 — PGS Null Pointer → Empty Pick Guidance (htskob001 / amr07 → ALL)

| Field | Value |
|-------|-------|
| Date | 2026-03-30 |
| Site | LOGISTEED Kobe (`htskob001`) |
| Robot | amr07 → ALL (65+ AMRs) |
| SW | 3.6.0-rc15 |
| Domain | robot (PGS/Config) |
| Mode | Deep (`--full`) |
| Confidence | HIGH |
| Priority | P1 |
| Squad | Sootballs Development |
| RCA | `investigations/92604/10_rca_report/RCA-92604-htskob001-amr07.md` |

**Root Cause (dual):**
1. **Primary:** Null pointer dereference in PGS trace linking. Cancel/timeout handler in `pgs_node.cpp:151` called `onReservationRequestRemoved()` → `pgs_robot.cpp:170` calls `_robot_trace.reset()` → null pointer at `pgs.cpp:310-330` → empty PGS response.
2. **Contributing:** `prioritize_top_priority:true` config at `pgs.cpp:252-257` with `TOP_PRIORITY_COST_WEIGHT=3` forced solver to always pair pickers with affected robot.

**Key Evidence:** Loki data EXPIRED (~30-day retention, incident 59 days old). Primary evidence from local code checkout + ADO tickets.

**Key Loki Queries (for future use at htskob001):**
```logql
{site="htskob001", deployment_name="amr07"} |~ "PGS|pgs|trace|null"
{site="htskob001", deployment_name="gbc"} |~ "Agent 7|prioritize_top_priority"
```

**Code Trace:** `pgs_robot.cpp:169-171` (trace reset), `pgs_node.cpp:151` (premature removal), `pgs.cpp:252-257,310-330` (null deref + priority weight). Fix PRs: #5817 (root fix, Dec 2025), #5853/#5861 (null check defense, Feb 2026), #5859 (additional protection).

**Release Management Gap:** PR #5817 merged to devel Dec 14, 2025 but NOT cherry-picked to 3.6.0-rc15 release branch — fix existed 6 weeks before incident.

**Similar Tickets:** 92694 (htskob001, ALL robots, fleet escalation), 92759 (htskob001, Bug: PGS empty response), 92892 (htskob001, amr11 recurrence).

**Config:** `sootballs_sites/sites/htskob001/master.yaml` — `guide.prioritize_top_priority: false` (now), was `true` during incident.

---

### 93839 — PGS Duplicate Guide Display / Premature Assignment (htskob001 / ALL)

| Field | Value |
|-------|-------|
| Date | 2026-02-13 |
| Site | LOGISTEED Kobe (`htskob001`) |
| Robots | ALL (41+ AMRs, no specific robot ID reported) |
| SW | 3.5.2-rc2 |
| Domain | PGS (Picker Guiding System) |
| Mode | Deep (`--full`) |
| Confidence | HIGH (0.85) |
| Priority | P2-Medium |
| Squad | Sootballs Development |
| RCA | `investigations/93839/10_rca_report/RCA-93839-htskob001-all-amrs.md` |

**Root Cause (dual):**
1. **Primary:** Duplicate guide display bug (Bug 94072 / PR #5705). In `servicing_tracker.cpp`, `markGuideReceived()` missing `_is_navigating = true` flag → ALICA re-displays guide on subsequent navigation → duplicate "Proceed" screen → picker follows second guide to potentially different robot still traveling to pick spot.
2. **Contributing:** Optimistic robot arrival time estimation (`a0=7.39, a1=1.516` → ~0.66 m/s effective speed) in congested 41-robot warehouse. No hard cutoff in cost function for maximum picker wait time.

**Key Evidence:** Loki incident data EXPIRED (~31-day retention, incident 45+ days old). Primary evidence from:
- Same-day Bug 94072 (Feb 13): duplicate "Proceed" display confirmed on AMR08/AMR09
- Sequential ADO ticket IDs (93837, 93838, 93839) — same batch of reports
- Current Loki sampling: "serviced without reservation" events still occurring (4 per 34h)
- Smoking gun log: `PgsRobot 1 serviced without reservation → attributed to picker from robot13`
- Code trace: PR #5705 one-line fix confirms the bug mechanism

**Key Loki Queries (for future PGS investigations at htskob001):**
```logql
{site="htskob001"} |~ "serviced without reservation"
{site="htskob001"} |~ "Messages not synced"
{site="htskob001"} |~ "reservation.*swap|swap.*reservation"
{site="htskob001", deployment_name="gbc"} |~ "PGS|pgs|picker_guiding"
```

**Code Trace:** `servicing_tracker.cpp:markGuideReceived()` (missing `_is_navigating = true`), `pgs.cpp:76-94` (getCost function), `pgs_robot.cpp` (reservation lifecycle/state machine), `pgs_node.cpp:178-190` (`isSynced()` guard), `converter_utils.cpp:isSynced()` (NavStatus vs PGS Request destination check). Fix: PR #5705 (Oct 9, 2025, devel → 3.6.0, NOT in 3.5.2-rc2).

**Similar Tickets:** 94072 (Bug, same day — duplicate Proceed display, PR #5705), 94358 (same symptom 5 days later, AMR11), 92571 (PGS after loading, wrong guide timing), 92604 (PGS null pointer — DIFFERENT root cause).

**Config:** `sootballs_sites/sites/htskob001/master.yaml` — `starved_robot_timeout: 300` (5 min, vs default 120s), `prioritize_top_priority: false`, `picker_waiting_cost_factor: 0.999` (default), robot arrival params `a0=7.39, a1=1.516`.

**Resolution:** SW update ticket 97433 planned April 7-10, 2026: htskob001 3.5.2-rc2 → 3.6.0 (includes PR #5705 fix + config changes: `starved_robot_timeout: 0`).

---

## Recurring Error Patterns

### BARCODE_TOPIC_CRITICAL

| Field | Value |
|-------|-------|
| Frequency | 7+ tickets across fleet |
| ROS node | `rr_pa_amr_barcode_scanner` |
| GBC behavior | "Agent N has multiple errors. No auto error action possible" |
| Common causes | USB-HUB failure/incompatibility, scanner cable disconnection, voltage/autosuspend |
| Recovery ladder | Cable replug → USB-HUB replacement → scanner cable replacement |
| Key tickets | 97294, 94472, 95469, 89981, 89980, 60004, 22651, 22157 |

### PLANNER_BLOCKED_GOAL at Charging Spots

| Field | Value |
|-------|-------|
| Frequency | 3 known tickets |
| Component | `smac_planner_hybrid` → `inCollision()` at goal cell |
| Common causes | Localization drift, narrow charging layout, physical obstruction |
| Recovery | Re-localization, map update, physical clearance |
| Key tickets | 97251 (isdsig001), 78269 (rupinz001), 85412 (adtsns001) |

### PGS Null Pointer → Empty Response ("Follow Me" Only)

| Field | Value |
|-------|-------|
| Frequency | 4 tickets in 5-day cluster (Jan 28 – Feb 3, 2026) at htskob001 |
| Component | `sootballs_pgs` → `pgs_robot.cpp:170` (trace reset), `pgs.cpp:310-330` (null deref) |
| Common causes | PGS request cancel/timeout → premature trace deletion → null pointer on next run() |
| Amplification | `prioritize_top_priority:true` forces solver to always pair with affected robot |
| Recovery | Rollback to 3.5.2-rc2, set `prioritize_top_priority: false` |
| Fix PRs | #5817 (root fix, devel Dec 2025), #5853/#5861 (null check, Feb 2026), #5859 |
| Fixed in | 3.6.0-rc16 |
| Key tickets | 92604, 92694, 92759, 92892 — all htskob001 |
| Structural lesson | Fix #5817 existed in devel 6 weeks before incident but wasn't cherry-picked to release branch |

### PGS Duplicate Guide Display → Premature Picker Assignment

| Field | Value |
|-------|-------|
| Frequency | 3+ tickets in Feb 2026 cluster at htskob001 (93837, 93838, 93839, 94358) |
| Component | `sootballs_pgs` → `servicing_tracker.cpp:markGuideReceived()` (missing `_is_navigating = true`) |
| Common causes | ALICA guide re-display on subsequent navigation → duplicate "Proceed" screen → picker follows wrong guide to still-traveling robot |
| Contributing | Optimistic robot arrival estimation (`a1=1.516` → ~0.66 m/s) in congested warehouse; no hard cutoff in cost function |
| Detection | `pgs.cpp:333-491` "serviced without reservation" after-the-fact detection (not prevention) |
| Recovery | SW update to 3.6.0 (includes PR #5705 fix) |
| Fix PRs | #5705 (one-line fix, Oct 9 2025, devel → 3.6.0) |
| Fixed in | 3.6.0 (NOT in 3.5.2-rc2) |
| Key tickets | 93839, 94072 (Bug, duplicate Proceed on AMR08/AMR09), 94358, 92571 |
| Loki evidence | `{site="htskob001"} \|~ "serviced without reservation"` — 4 events per 34h still occurring on 3.5.2-rc2 |

### AMCL Localization Jump in Open-Space Areas

| Field | Value |
|-------|-------|
| Frequency | 2+ tickets at mncyok001, recurring pattern |
| Component | `rr_amcl` → particle filter resampling |
| Common causes | Wide resampling std_dev (0.21/0.16) in warehouse areas with few static lidar features |
| Recovery | Manual intervention (robot in grey area), re-localization |
| Fix | `resample_position_std_dev: 0.21→0.1`, `resample_angular_std_dev: 0.16→0.05` |
| Fix PRs | rr_localization #403 (devel), #404 (release/2.1), targeted for 3.5.2-rc4 |
| Key tickets | 95699 (mncyok001, amr01), 96113 (mncyok001, amr02, parent bug) |

### TASK_RECOVERY_LOCATION_VALIDATION_FAILURE (Error 2002)

| Field | Value |
|-------|-------|
| Frequency | 1 known ticket (first recorded instance) |
| Component | `rr_amr_routing/route_manager.cpp:222` (hardcoded map_id=0), `rr_gbc/agent_item.cpp:226-233` (waiting loop) |
| Common causes | Map ID renumbered during deployment; GBC hardcodes map_id=0 default |
| Amplification | `task_recovery_timeout=999999999` (~31.7 years) — no timeout escape |
| Recovery | Full site reboot + manual task recovery |
| Recurrence risk | HIGH — any deployment changing map IDs triggers same failure |
| Key tickets | 97635 (hlcksg001, agents 2 & 19) |

---

## Loki Label Patterns by Site

| Site Code | `site` label | `deployment_name` pattern | Notes |
|-----------|-------------|--------------------------|-------|
| skourw001 | skourw001 | wlan-timeout-detector, gbc, auth, ims, gwm, journald | Per-service deployment names |
| isdsig001 | isdsig001 | isdsig001 (site-as-deployment) | Both labels = site code |
| stlnwt001 | stlnwt001 | amr01, gbc, journald (per-service) | Labels diverge — always use `site=` |
| hlcksg001 | hlcksg001 | gbc, gwm, ims, auth (per-service) | 20 AMRs, GBC uses "agent N" for robots |
| mncyok001 | mncyok001 | amr01..N (per AMR), gwm | Robot logs forwarded to Loki; 04:20 UTC window confirmed |
| htskob001 | htskob001 | amr01..amr65, gbc (per-robot) | 65+ AMRs, deployment_name="amr07" (not "gbc"), ~30-day Loki retention |

**Rule:** Always start with `{site="<code>"}` to check data exists, then narrow by `deployment_name`. Never assume `deployment_name` = site code.
