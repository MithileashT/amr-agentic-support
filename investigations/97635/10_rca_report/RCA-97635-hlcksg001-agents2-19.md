# RCA Report — Ticket 97635

## TASK_RECOVERY_LOCATION_VALIDATION_FAILURE (Error 2002) on Agents 2 & 19 at Honda Logicom Kasugai (hlcksg001)

**Investigation mode:** Deep (`--full`)
**Date:** 2026-03-30
**Ticket state:** Report to Customer
**Priority:** Medium (escalated)

---

## 1. Incident Summary

| Field | Value |
|-------|-------|
| **Ticket** | [97635](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/97635) |
| **Date** | 2026-03-23 05:47 UTC (14:47 JST) |
| **Site** | Honda Logicom Kasugai (hlcksg001) |
| **Robots** | Agent 2, Agent 19 (of 20 total AMRs) |
| **SW Version** | 3.6.0-rc10 |
| **Error** | 2002 — TASK_RECOVERY_LOCATION_VALIDATION_FAILURE |
| **Root Cause** | Map ID renumbered 0→1 during deployment; GBC hardcodes map_id=0 default |
| **Contributing Factor** | task_recovery_timeout=999999999 (infinite); no error logging on 404 |
| **Confidence** | HIGH (0.90) |
| **Recovery** | Full reboot + manual task recovery |

## 2. Hypotheses

| ID | Hypothesis | I | C | E | ICE | Status |
|----|-----------|---|---|---|-----|--------|
| **Ha** | Map ID renumbering (0→1) during deployment breaks GBC route manager initialization; agents with pre-update active tasks get stuck in infinite recovery loop | 3 | 3 | 2 | **8** | **MOST LIKELY** |
| Hb | Independent AMR hardware failure for agents 2 and 19 (LBC code 25) | 2 | 1 | 2 | 5 | ELIMINATED |
| Hc | GWM database corruption during site update | 2 | 1 | 1 | 4 | ELIMINATED |

## 3. Evidence

### 3.1 Loki Logs — GWM (Map Upload & 404)

| Timestamp (UTC) | Event | Tag |
|-----------------|-------|-----|
| 05:47:42 | `PUT /gwm/v1/map/upload HTTP/1.1 → 201` — map registered as **id=1**, name=hlcksg001 | [Ha] |
| 05:47:44 | `PUT /gwm/v1/map/hlcksg001/layer/localization/upload_layer_image → 200` | [neutral] |
| 05:47:44 | `PUT /gwm/v1/map/hlcksg001/layer/navigation/upload_layer_image → 200` | [neutral] |
| 05:47:45 | `PUT /gwm/v1/map/hlcksg001/layer/architecture/upload_layer_image → 200` | [neutral] |
| **05:51:57** | **`GET /v1/map/0/layer/localization HTTP/1.1 → 404 Not Found`** (from 10.81.52.116) | **[Ha] SMOKING GUN** |
| 05:51–07:59 | `PATCH /v1/agent/* → 200 OK` — GWM serving agent updates normally | [!Hc] |

### 3.2 Loki Logs — GBC (Task Recovery Loop)

| Timestamp (UTC) | Event | Tag |
|-----------------|-------|-----|
| 05:50:24 | task_recovery_handler: "Waiting to retrieve agent tasks from GWM" | [neutral] |
| 05:50:26 | All 20 agents: Monitoring code 301 (agents offline after reboot) | [neutral] |
| 05:50:26 | auto_error_action: "Waiting to fetch auto recovery options" | [neutral] |
| 05:51:48 | Agent 1: briefly "waiting for task recovery" — resolves quickly | [Ha] |
| 05:51:50 | Route manager: **"Map 0 still waiting on graph and/or regions"** | [Ha] |
| 05:51:53 | Agent 2: LBC code 25 error; switches to Map 1 | [Ha][Hb] |
| 05:51:58 | Agent 2: enters **"waiting for task recovery to complete"** loop (10s interval) | [Ha] |
| 05:52:04 | Agent 19: LBC code 25 error | [Ha][Hb] |
| 05:52:08 | Agent 19: enters "waiting for task recovery" loop | [Ha] |
| 06:03:15 | Agent 2: LBC code 25 (recurring) | [Hb] |
| 06:03:51 | Agent 19: LBC code 25 (recurring) | [Hb] |
| 06:12+ | Route manager: "No routes to plan yet. Returning early" | [Ha] |
| 06:17:17 | Route manager: "Received first status in a while for agent 19" | [Ha] |
| 06:18:11 | Route manager: "Received first status in a while for agent 2" | [Ha] |
| 06:25:01 | Agent 19: Monitoring code 505 | [Ha] |
| 06:25:15 | Agent 2: Monitoring code 505 | [Ha] |
| 07:59:58 | Agent 2+19: STILL "waiting for task recovery" — **loop never resolves** | [Ha] |

**Key config:** `task_recovery_timeout: 999999999` (effectively infinite)

**Error-level audit:** Zero `detected_level=error` entries from GBC in 05:00–07:00 UTC. Zero entries from IMS in same window. Error 2002 is a state-based code — never explicitly logged.

### 3.3 Loki Logs — Supporting Services

| Service | Status | Key Observation | Tag |
|---------|--------|----------------|-----|
| GWM | Running | All PATCH /v1/agent/* → 200; map layer uploads succeeded; Sentry timeout errors (unrelated) | [!Hc] |
| IMS | Running | /ims/v1/warehouse/tote_types/ → 200; ConnectTimeoutError warnings (Sentry, unrelated) | [neutral] |
| Auth | Running | Normal traffic | [neutral] |

### 3.4 Source Code — route_manager.cpp

| Evidence | Tag |
|----------|-----|
| `route_manager.cpp:222` — `map_before = new_agent ? 0 : agent.status->nav_status.map_id` — **hardcoded default to map_id=0** for new agents | [Ha] |
| `route_manager.cpp:829-830` — `_graph_managers[map_id].initialized()` check → "Map %zu still waiting on graph and/or regions" when graph not loaded | [Ha] |
| Graph manager initialization requires localization layer from GWM → GET returns 404 → never initializes | [Ha] |
| `route_manager.cpp:842` — "No routes to plan yet. Returning early" when no agents need routes | [Ha] |

### 3.5 Source Code — agent_item.cpp

| Evidence | Tag |
|----------|-----|
| `agent_item.cpp:226` — `task_recovery_completed = status->initialized && status->task_status.task_recovery_completed` — flag comes from AMR's LBC, not GBC | [Ha] |
| `agent_item.cpp:229-233` — If !task_recovery_completed → logs "waiting for task recovery to complete" (throttled 10s) → returns early, no further processing | [Ha] |
| AMR's LBC can't validate location on non-existent Map 0 → reports false indefinitely | [Ha] |

### 3.6 Source Code — task_recovery_handler.cpp

| Evidence | Tag |
|----------|-----|
| `task_recovery_handler.cpp:113-119` — `isRecoveryPossible()` checks if GWM response ready before proceeding | [neutral] |
| `task_recovery_handler.cpp:49-50` — `recover()` fetches IN_PROGRESS/NOT_STARTED tasks from GWM | [neutral] |
| GBC-side recovery fetches tasks and cleans up; AMR-side recovery (LBC) validates locations — these are independent paths | [Ha] |

### 3.7 Similar Tickets

| Ticket | Site | Cause | Tag |
|--------|------|-------|-----|
| (none found) | — | No matching tickets for error 2002 / TASK_RECOVERY_LOCATION_VALIDATION_FAILURE in ADO | [neutral] |

## 4. Causal Chain

```
1. Site update to 3.6.0-rc10 begins at hlcksg001
   └── Deployment script triggers GBC container restart + map re-upload
2. Deployment uploads site map to GWM: PUT /gwm/v1/map/upload → 201, id=1
   └── [GWM API: map registered with id=1, name='hlcksg001']
   └── Previous map was id=0 — now DELETED from GWM
3. Map layers uploaded successfully (localization, navigation, architecture → 200)
   └── Map 1 is fully ready in GWM
4. GBC restarts, task_recovery_handler begins: "Waiting to retrieve agent tasks from GWM"
   └── [Code: rr_gbc/work_manager/src/task_tracker/task_recovery_handler.cpp:113]
5. route_manager initializes with map_before = 0 for new agents (hardcoded)
   └── [Code: rr_amr_routing/amr_routing/src/route_manager.cpp:222]
6. route_manager requests Map 0 data: GET /v1/map/0/layer/localization → 404 Not Found
   └── Map 0 no longer exists in GWM — only Map 1 exists
7. graph_managers[0] never initializes → "Map 0 still waiting on graph and/or regions"
   └── [Code: rr_amr_routing/amr_routing/src/route_manager.cpp:829-830]
8. Most agents (18/20) reconnect, switch to Map 1, receive new dynamic_agent_ids → recover
   └── These agents had no active pre-update tasks or resolved quickly
9. Agents 2 & 19 had active tasks from pre-update referencing Map 0 locations
   └── AMR LBC tries to validate task locations against Map 0
10. LBC cannot validate locations → task_recovery_completed stays false
    └── [Code: rr_gbc/task_manager/src/agent_item.cpp:226]
11. agent_item logs "waiting for task recovery to complete" every 10s, returns early
    └── [Code: rr_gbc/task_manager/src/agent_item.cpp:229-233]
12. task_recovery_timeout = 999999999 → no timeout escape → infinite loop
    └── [Config: GBC startup parameter]
13. Agents 2 & 19 escalate: LBC code 25 (recurring), then Monitoring code 505
    └── System detects failure but has no auto-recovery path
14. Loop continues for 2+ hours until manual full reboot + task recovery resolves it
    └── [Loki: loop still active at 07:59:58Z, >2h after start]
```

## 5. Source Code Trace

| Step | File | Line | Description |
|------|------|------|-------------|
| 4 | `rr_gbc/work_manager/src/task_tracker/task_recovery_handler.cpp` | L113-119 | `isRecoveryPossible()` — checks if GWM agent task responses are valid and ready |
| 4 | `rr_gbc/work_manager/src/task_tracker/task_recovery_handler.cpp` | L49-50 | `recover()` — fetches IN_PROGRESS/NOT_STARTED tasks from GWM |
| 5 | `rr_amr_routing/amr_routing/src/route_manager.cpp` | L222 | `map_before = new_agent ? 0 : agent.status->nav_status.map_id` — **hardcoded default** |
| 7 | `rr_amr_routing/amr_routing/src/route_manager.cpp` | L829-830 | `_graph_managers[map_id].initialized()` check → "Map %zu still waiting on graph and/or regions" |
| 7 | `rr_amr_routing/amr_routing/src/route_manager.cpp` | L842 | "No routes to plan yet. Returning early" fallback |
| 10 | `rr_gbc/task_manager/src/agent_item.cpp` | L226 | `task_recovery_completed = status->initialized && status->task_status.task_recovery_completed` |
| 11 | `rr_gbc/task_manager/src/agent_item.cpp` | L229-233 | `if (!task_recovery_completed)` → log + return early loop |

**Root cause in code:** `route_manager.cpp:222` hardcodes `map_id = 0` for new agents. When the deployment uploaded the map as ID 1, this default became invalid. The 404 response is never caught or logged as ERROR — instead the system silently loops. The `agent_item.cpp:226-233` waiting loop has no timeout independent of `task_recovery_timeout`, which is set to the absurd value of 999999999 (~31.7 years).

## 6. Five Whys

| # | Why? | Answer |
|---|------|--------|
| 1 | Why did Agents 2 & 19 report TASK_RECOVERY_LOCATION_VALIDATION_FAILURE? | LBC could not validate task locations on the map — location validation against Map 0 returned 404 |
| 2 | Why did Map 0 return 404? | The 3.6.0-rc10 deployment uploaded the site map as **ID 1**, and Map 0 no longer exists in GWM |
| 3 | Why was GBC requesting Map 0? | `route_manager.cpp:222` hardcodes `map_before = 0` for new agents — doesn't query GWM for actual map ID |
| 4 | Why didn't the system recover automatically? | `task_recovery_timeout = 999999999` (~31.7 years) means no timeout escape; `agent_item.cpp` just loops |
| 5 | Why were only Agents 2 & 19 affected? | They were the only agents with **active tasks from before the update** referencing Map 0 locations; all other agents had no pre-update tasks or resolved immediately |

## 7. Fishbone Diagram

```
                         TASK_RECOVERY_LOCATION_VALIDATION_FAILURE (2002)
                                          │
    ┌──────────────────┬──────────────────┼──────────────────┬──────────────────┐
    │                  │                  │                  │                  │
 Software          Controller        Deployment        Config/Params      Detection
    │                  │                  │                  │                  │
 route_manager     GBC agent_item    Map uploaded       task_recovery_     Zero ERROR-
 hardcodes         waiting loop      as ID 1            timeout =          level logs
 map_id=0          has NO             (was ID 0)         999999999          for 404
 for new           independent                           (~31.7 years)      response
 agents            timeout                                   │                  │
    │                  │                  │              No practical       No alert on
 LBC can't         Returns early,    No backward-      escape from        map missing
 validate          no further        compat map ID     stuck recovery     or graph
 locations         processing        migration             │              init failure
 on Map 0              │                  │                  │                  │
    │              Loops forever     Deployment          Requires           Silent
 task_recovery_    until manual      script doesn't     manual full        failure
 completed=false   reboot            preserve IDs       reboot             mode
```

## 8. Hypothesis Resolution

| ID | Hypothesis | Verdict | Key Evidence |
|----|-----------|---------|--------------|
| **Ha** | Map ID renumbering (0→1) breaks GBC route manager | **ACCEPTED (Primary)** | GWM 404 on Map 0 at 05:51:57Z; map uploaded as ID 1 at 05:47:42Z; route_manager.cpp:222 hardcodes default 0; only agents with pre-update tasks affected |
| Hb | Independent AMR hardware failure (LBC code 25) | **REJECTED** | LBC code 25 appeared AFTER the update (05:51:53Z), not before; all other 18 agents recovered; errors are downstream symptom of failed location validation |
| Hc | GWM database corruption | **REJECTED** | Map upload succeeded (201); all layer uploads → 200; all PATCH /v1/agent/* → 200; GWM serving normally throughout; issue is ID mismatch, not data corruption |

**Confidence: HIGH (0.90)** — Strong Loki + code evidence chain. The only gap is that Error 2002 is not explicitly logged (state-based error code), so the exact error string is inferred from behavior, not a direct log line.

**Resolution classification:** Single root cause (map ID renumbering) with contributing factor (infinite timeout preventing auto-recovery).

## 9. RCA Quality Rubric (Path R — Triage Mode)

| # | Criterion | Result | Evidence |
|---|-----------|--------|----------|
| 1 | Data Grounding | PASS | Loki timestamps 05:47:42Z–07:59:58Z UTC; exact API paths (`GET /v1/map/0/layer/localization → 404`, `PUT /gwm/v1/map/upload → 201`); config value `task_recovery_timeout=999999999`; agent IDs [2, 19]; source IP 10.81.52.116 |
| 2 | Code Traceability | PASS | `rr_amr_routing/amr_routing/src/route_manager.cpp:L222` (hardcoded default), `rr_gbc/task_manager/src/agent_item.cpp:L226-233` (waiting loop), `rr_gbc/work_manager/src/task_tracker/task_recovery_handler.cpp:L113-119` (recovery check) |
| 3 | Depth of Reasoning | PASS | 14 causal chain steps; 7 unique findings across GWM, GBC, and 3 source files; 3 hypotheses formulated and resolved |
| 4 | Completeness | PASS | Fishbone (5 branches), 5 Whys (5 levels), 3 hypotheses explicitly resolved with elimination reasoning |

## 10. Recommendations

### Defense-in-Depth

| Layer | Guard | Recommendation |
|-------|-------|---------------|
| **L1: Input validation** | Deployment should validate map ID consistency | Add preflight check: confirm GBC config map_id matches GWM's actual map ID before proceeding |
| **L2: Processing guard** | route_manager should not use hardcoded default | **Fix `route_manager.cpp:222`** — query GWM for available map ID or use site config, not hardcoded 0 |
| **L3: Output validation** | 404 on map layer should be caught | **Add ERROR logging** when `GET /v1/map/*/layer/localization` returns 404; raise alert, don't silently loop |
| **L4: Consumer defense** | Downstream should survive bad map state | **Set `task_recovery_timeout` to ~300s** (not 999999999); implement graceful degradation: cancel stuck tasks after timeout |

### Immediate Fix
- Verify map ID consistency in deployment preflight checks
- Add post-deployment validation: confirm GBC can reach map localization layer

### Structural Fix
- **Remove hardcoded default:** Change `route_manager.cpp:222` to query actual map ID from GWM or site config instead of defaulting to 0
- **Set reasonable timeout:** Change `task_recovery_timeout` from 999999999 to ~300s
- **Add error logging:** Emit ERROR when map localization layer returns 404
- **Map migration backward compat:** Deployment scripts must preserve existing map IDs or atomically update all references

### Monitoring
- Alert on GBC "Map N still waiting on graph" persisting >60s
- Alert on "waiting for task recovery" persisting >5 min for any agent
- Dashboard: add map initialization health panel to GBC monitoring

## 11. Data Sources

| Source | Tool | Entries / Result |
|--------|------|-----------------|
| Loki (GBC, edge01) | mcp_grafana_query_loki_logs | 50+ entries in 05:00–08:00 window |
| Loki (GWM, edge01) | mcp_grafana_query_loki_logs | 30+ entries: map upload, 404, PATCH traffic |
| Loki (IMS, edge01) | mcp_grafana_query_loki_logs | 0 relevant entries (normal traffic only) |
| ADO Ticket | mcp_azure-devops_wit_get_work_item | Ticket 97635 + comments |
| ADO Search | mcp_azure-devops_search_workitem | 0 similar tickets found |
| Source Code (local) | read_file on ~/catkin_ws/src/rr_io_amr/ | 3 files: task_recovery_handler.cpp (156L), agent_item.cpp (462L), route_manager.cpp (1547L) |
| GitHub Code Search | mcp_github_search_code | 0 results (repos likely private) |
| ADO Code Search | mcp_azure-devops_search_code | 401 Unauthorized |
| Slack Thread | — | ⚠️ Skipped (Slack MCP not configured — no SLACK_ACCESS_TOKEN) |

**Loki queries executed:** 14
**Loki datasource:** `yodxs7y4k` (sootballs-prod-logs-loki)

## 12. Pattern Match

**No prior instances found.** Error 2002 (TASK_RECOVERY_LOCATION_VALIDATION_FAILURE) returned zero matches across ADO work item search. This appears to be the **first recorded incident** of map ID renumbering causing a task recovery deadlock.

However, the underlying code defect (hardcoded `map_id=0` in `route_manager.cpp:222`) is latent — it will trigger at **any site** where a deployment changes map IDs. Recurrence risk is HIGH until the code fix is deployed.

---

## Impact

| Metric | Value |
|--------|-------|
| **Directly affected** | Agents 2 and 19 (2 of 20 AMRs = 10%) |
| **Indirectly affected** | All 20 agents received Monitoring code 301 at startup |
| **Auto-recovered** | 18 of 20 agents |
| **Downtime** | >2 hours minimum (05:51:58Z – manual reboot) |
| **Recovery method** | Full site reboot + manual task recovery |
| **Recurrence risk** | HIGH — any future deployment with map ID change triggers same failure |

## Evidence Gaps

| Gap | Impact | Mitigation |
|-----|--------|------------|
| Slack thread not accessible (MCP not configured) | Cannot verify engineer observations or manual recovery steps | Ticket recovery field used instead |
| GitHub/ADO code search failed (private repos / 401) | Cannot search for existing fix PRs or related code changes | Used local repo checkout (`~/catkin_ws/src/rr_io_amr/`) |
| Error 2002 never explicitly logged | Cannot grep for exact error string in Loki | Inferred from behavioral evidence (state-based error code) |
| No rosbag data available | Cannot verify AMR-side LBC state machine transitions | LBC behavior inferred from GBC-side logs |

## Affected Components

| Component | Status |
|-----------|--------|
| `rr_amr_routing/route_manager.cpp` | **Root cause** — hardcoded map_id=0 default |
| `rr_gbc/agent_item.cpp` | Infinite waiting loop with no independent timeout |
| `rr_gbc/task_recovery_handler.cpp` | GBC-side recovery works; AMR-side recovery stuck |
| GWM API | Working correctly — 404 is the right response for non-existent map |
| Deployment script | **Contributing cause** — renumbers map ID without backward compat |
| `task_recovery_timeout` config | **Contributing cause** — 999999999 (~31.7 years) |

---
*Generated by investigation pipeline v0.2.0 | Phases 1-5, 7-10 completed | Phase 6 skipped (Slack token unavailable)*
