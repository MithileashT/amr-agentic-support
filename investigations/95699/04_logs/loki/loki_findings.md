# Loki Evidence Summary — Ticket 95699

## Site: mncyok001 | Robot: amr01 | Time: 2026-03-03 ~04:20 UTC (13:20 JST)

## Key Events (Chronological)

### 04:21:03 UTC — LocalizationTracker terminate
- `[ros.alica_ros_proxy.amr01]: [RunnableObject] LocalizationTracker, status: terminate`

### 04:21:22 UTC — AMCL Max Jump (ROOT TRIGGER)  
- `[ERROR] [ros.rr_amcl]: Max jump detection reached`
- AMCL particle filter detected position estimate jumped beyond threshold

### 04:21:23 UTC — Localization Lost
- `[WARN] [ros.lbc.syncUpdate]: Lost localization`

### 04:21:24 UTC — Localization Recovered  
- `[INFO] [ros.lbc.syncUpdate]: Recovered localization`
- Recovered 1 second after loss — possibly converged to wrong position

### 04:21:55 UTC — LocalizationTracker restart
- `LocalizationTracker, status: init` → `status: run`

### 04:22:21 UTC — First path collision errors near loading spot
- Poses (51.77, 38.27) → (51.88, 40.27) → (50.72, 41.58)
- All at "between indexes 0 and 1" = robot's current position in grey zone
- EN_ROUTE CtxId:71, HandleRoute terminated with Unknown result
- STATUS_ARRIVED_AT_GOAL sent despite collisions

### 04:22:36 UTC — Pick/Drop action accepted
- `mcb/pick_drop Goal Accepted` (seq_id=18)
- USER_ID_VERIFY actions

### 04:35:54-59 UTC — New navigation goal assigned
- route_id: 9476 then 9490, destination node 650 at (28.975, 18.925)
- Checkpoints along X≈49.7, Y=20-35 corridor
- DWA planner failures: "No valid command" code 102
- "Executing plan failed"

### 04:36-04:37 UTC — Extensive collision cascade
- Robot physically at poses (25.77, 13.22) → (19.30, 3.41) — ALL in grey area
- These positions are FAR from the assigned route (X≈49.7 corridor)
- ~1 second between each collision error — robot still physically moving through grey zone

## Analysis
- AMCL jump detection at 04:21:22 triggered localization loss
- Recovery at 04:21:24 may have converged to incorrect position
- Robot position (19-25, 3-13) is completely off the assigned route (49.7, 20-35)
- Path processor flagged every position as collision, DWA had no valid commands
- Despite no valid commands, robot appears to have continued physical movement through grey area
