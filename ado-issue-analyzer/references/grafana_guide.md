# Grafana Query Guide

Reference for querying OKS Grafana (Loki logs, Tempo traces, Prometheus metrics) via MCP.

## Component Scoping — Which Data Source to Query

| Ticket mentions... | Start with | Expand to |
|---|---|---|
| Robot error (NAV_, LBC_, motor, slip, MA) | Loki logs → Tempo traces | Rosbag, then code |
| Battery exchange / lifter (BEX, LIFTER_, LBC_UNEXPECTED) | Loki logs → Tempo traces | Rosbag, then code |
| Robot reboot / power loss / shut down unexpectedly | Loki logs → Tempo traces | journald logs, rosbag |
| Fleet/edge/server issue | Loki logs → Tempo traces | Rosbags, then code |
| Bin routing (bins not coming, idle robots, assignment failure) | Loki logs — see RCS/fleet section below | Site config, then code |
| WMS (order, ASN, inventory, container) | DB (`rapyuta_wms`) | DB (`oks_wms_interface`), then code |
| OWM (bin, operation, flow, tile, spot) | DB (`rapyuta_owm`) | DB (`oks_wms_interface`), then code |
| Operation lifecycle (duplicate ops, conflicting ops) | Operation scheduler code | OWM SQL functions, compatibility table |
| GWM (task, workflow, agent, error config) | DB (`gwm_core`) | Loki logs, edge rosbag |
| System UI / Handy Terminal — **wrong data** | DB (backend that owns data) | Code |
| System UI / Handy Terminal — **UI behavior bug** | Code | DB if data issue suspected |
| Station UI / station verification | Loki logs + Tempo traces + DB (`rapyuta_owm`) | Server rosbag, station rosbags |
| Picking / DAS flow (button state, operation stuck) | Loki logs + Tempo traces | DB (`rapyuta_owm`), then code |

**Principles**: Loki first (fast, always available). **Tempo always** — traces instrument stations, operation scheduler, and fleet, not just robots. Frontends are DB clients — wrong data → DB, UI bug → code. Trace to the decision-maker — when duplicate operations exist, root cause is `oks_operation_scheduler` (decider), not `rapyuta-owm` (executor).

## Dashboards

Known UIDs (try first). Fall back to `search_dashboards` if these fail.

| Dashboard | UID | Use for |
|---|---|---|
| Logs Viewer | `DayN0oTVk` | Loki logs — usually linked from tickets in `links.txt` |
| Prod Trace Viewer 2.0 | `yK2erp1Vk` | Tempo traces — NOT linked from tickets, must query directly |

**Fallback**: If known UIDs return 404 or the environment differs, use `search_dashboards`. If a Grafana URL is in `links.txt`, extract the UID from the URL path (`/d/<UID>/...`).

## Parsing Grafana URLs from links.txt

Ticket URLs embed all the variables needed for queries:

```
https://oks-dashboards.rapyuta.io/d/DayN0oTVk/logs-viewer?orgId=2&from=1773102120000&to=1773105720000&var-site=nippannakano001&var-hostname=edge01&var-deployment_name=oks_server&var-hostname=oksbot69&var-deployment_name=oks_bot_69
```

Extract:
- `from` / `to` — Unix milliseconds, use directly in Grafana MCP time range params
- `var-site` — site name (no hyphens, lowercase)
- `var-hostname` — one or more hostnames (edge device, robot names)
- `var-deployment_name` — one or more deployment names

## Loki Log Queries

### Gotchas

1. **Do NOT filter by `level` label** — OKS log streams use `detected_level` or omit the level label entirely. Filtering `{level=~"error|warn"}` returns empty results.
2. **Use content regex `|~` instead** — always filter by message content, not structured level labels.
3. **Start broad, narrow down** — query without level filter first, then add regex for known error patterns.
4. **Time window matters** — start with the ticket's time range from the Grafana URL, then expand if needed.

### Query Patterns

All queries use `{hostname=~"<robot_name>"}` (or `<edge_device>` for fleet). Append the `|~` filter from this table:

| Category | Filter regex |
|---|---|
| Robot errors (NAV_, LBC_, motor, BEC) | `"(?i)NAV_BAD\|estimator\|bec\|motor.*error\|motor.*recovery\|aux_voltage\|sensorbar"` |
| PLC / cmd_vel drop | `"(?i)PLC\|local_error\|cmd_vel.*drop\|cmd_vel_navigation"` |
| Fleet / edge errors | `"(?i)error\|fatal\|exception\|timeout\|disconnect"` |
| Specific error code | `"NAV_BAD_ESTIMATOR_STATUS\|estimator_status.*5"` |
| BEC sequence | `"(?i)BEC\|aux.?voltage\|motor.*recover\|skip.*recovery\|powered.*by.*aux"` |
| Sensorbar health | `"(?i)sensorbar.*health\|curve.*fitting\|reflectance"` |
| Elevator / floor | `"(?i)elevator\|floor\|lift\|going.*to.*floor"` |

### WMS/OWM Log Queries

**WMS/OWM tickets often lack Grafana URLs in `links.txt`** — unlike robot issues, they typically only have the shared download URL. Construct queries from scratch using: site name (from ticket metadata), edge hostname (from `version.txt` or ticket), and deployment names. Use `Custom.TimeofOccurrence` for the time range.

**Multi-deployment strategy**: WMS issues surface across multiple deployments. Query BOTH `owm_v2` AND `wms_server` to see the full OWM→WMS call chain. The error often surfaces in OWM (HTTP 500) but the root cause is in WMS validation.

**Call chain**: Station controller → OWM (`setInReview` → `create_pick_wms_transactions`) → WMS (`inventoryTransactions` API). Query OWM for the HTTP 500, then WMS for the underlying SQL error.

**OWM errors (operation lifecycle, transaction creation, lock contention):**
```logql
{hostname=~"<edge_device>", deployment_name="owm_v2"} |~ "(?i)setInReview|create_pick|Transaction creation failed|500|routing|operation.*\\d+|migrate|deadlock|lock.?timeout|could not obtain|serialization.?failure|concurrent.?update"
```

**WMS errors (inventory transactions, OLF validation, lock contention):**
```logql
{hostname=~"<edge_device>", deployment_name="wms_server"} |~ "(?i)transaction|order_line_fragment|FAILED|EXTERNAL_SHIPPING|invalid_order|insufficient|deadlock|lock.?timeout|could not obtain|serialization.?failure|concurrent.?update"
```

**WMS interface errors (GWM-WMS sync):**
```logql
{hostname=~"<edge_device>", deployment_name=~"wms_interface.*"} |~ "(?i)error|failed|500|sync|timeout"
```

**Station-side errors (picking flow):**
```logql
{hostname=~"<edge_device>", deployment_name=~"oks_station.*"} |~ "(?i)error|pick|DAS|transaction|failed"
```

### RCS / Fleet / Bin Keeper / Bin Assigner Log Queries

**For fleet and bin routing issues** (bins not coming to station, idle robots, bin assignment failures), query `oks_server` on the edge device. These logs come from the C++ bin_keeper and bin_assigner nodes.

**Bin assignment stalls (most diagnostic — query first):**
```logql
{hostname=~"<edge_device>", deployment_name="oks_server"} |~ "No assignable bins|computeAssignments"
```

**Station occupancy (smoking gun for tile saturation):**
```logql
{hostname=~"<edge_device>", deployment_name="oks_server"} |~ "computeQueuingOccupancy|QF=|QO=|QR="
```
Returns lines like: `Station 1 has occupancy QF=0/12/12, QO=6/6, QR=0/4, Station=7/8`. Key: `QF=assignable/occupied/capacity`. If QF assignable is 0 and QO is at capacity, the station pipeline is deadlocked.

**Bin keeper assignment failures (expected_location not set):**
```logql
{hostname=~"<edge_device>", deployment_name="oks_server"} |~ "greedyAssignOne|no assignable expected_location|Keep STATION location.*free for moving"
```

**L2 overload / vacate failures:**
```logql
{hostname=~"<edge_device>", deployment_name="oks_server"} |~ "L2 load size still exceeded|bins to vacate|NDeepController"
```

**L2 region sizing warnings:**
```logql
{hostname=~"<edge_device>", deployment_name="oks_server"} |~ "L2 region size.*did not reach target"
```

**Bin assigner workflow status (robot fleet availability):**
```logql
{hostname=~"<edge_device>", deployment_name="oks_server"} |~ "oks_bin_assigner_node.*Workflow.*bins.*agents"
```
Returns lines like: `Workflow: station-105 has 2/3 bins and 2/2 agents (2 eventually assignable)`.

**Diagnostic sequence for "bins not coming to station" tickets:**
1. Query `computeQueuingOccupancy` first — frozen occupancy = deadlock
2. Query `greedyAssignOne` failures — reveals if bin_keeper can't find tiles
3. Query `L2 load size still exceeded` — reveals if L2 is overloaded
4. Query `No assignable bins` — confirms bin_assigner is stalled
5. If all above show saturation, check site config overrides (bin_keeper_overrides.yaml) against defaults

Call Loki via Grafana MCP tools (`query_loki_logs`, `query_loki_stats`, `query_loki_patterns`). Convert Unix ms timestamps to RFC3339.

### Useful LogQL Metric Queries (beyond the workflow)

```logql
# Error rate per deployment
sum by (deployment_name) (count_over_time({hostname=~"<robot>"} |~ "(?i)error" [5m]))

# Log volume by hostname (detect sudden silence or flood)
sum by (hostname) (count_over_time({hostname=~"<robot>"} [5m]))

# Absent logs (device stopped emitting)
absent_over_time({hostname=~"<robot>"} [10m])
```

For the core Loki API tools (stats, patterns, spike detection), see the Loki Analysis Workflow section at the end of this file.

Use `list_loki_label_values` if hostname doesn't match.

## Tempo Trace Queries

### OKS Span Attributes

Use `tempo_get-attribute-names` to discover available attributes. Known OKS-specific attributes:

- `resource.service.name` — robot name (e.g., `"oksbot69"`)
- `span.estimator_status` — 0=OK, 5=degraded, 6=position corruption
- `span.sensorbar_health` — -1=unhealthy
- `span.collision_detected` — boolean
- `span.robot_location` — coordinates
- `span.operation` — current task
- `span.task_status` — task execution status

### Example Queries

```traceql
# Robot state
{resource.service.name="<robot>" && span.estimator_status=5}
{resource.service.name="<robot>" && span.sensorbar_health=-1}

# Station/operation (from oks_operation_scheduler, oks_station_verification_system)
{resource.service.name="oks_operation_scheduler" && span.stationId=4}
{resource.service.name="oks_station_verification_system" && status=error}
{span.operationId=328}

# Discover what services emit traces at a site
{resource.site="<site_no_dashes>"}
```

### Station/Operation Trace Queries

For picking/DAS/operation lifecycle tickets, Tempo traces are critical — they contain:
- **OperationSchedulerStats** spans with `totalInReview`, `totalInProgress`, `totalOperations` per station — reveals which station has stuck operations
- **Pick** spans from `oks_station_verification_system` with `STATUS_CODE_ERROR` — reveals Python tracebacks (e.g., `KeyError`) that don't appear in Loki
- **setInReview** child spans showing the OWM API call chain
- **PickStationIdle** spans showing when stations went idle

**Lesson from #97206:** Skipping Tempo for "not a robot issue" missed three critical findings: (1) the stuck op was on station 4, not station 3, (2) station 3 had `KeyError: 43` in every Pick trace, (3) `interaction_data` attribute was never populated in any trace.

## Hostname to Deployment Mapping

When you have a device name from the ticket but need to know which Loki deployment to query:

| Hostname contains | Deployment patterns | Notes |
|---|---|---|
| `oksbot` | `oks_bot_*` | Robot application logs |
| `bec` | `oks_bec_*` | Battery Exchange Cabinet |
| `station` | `oks_station_*` | Station controller |
| `elevator` | `oks_elevator_*` | Elevator controller |
| edge device name | `oks_server`, `wms_server`, `owm_v2` | Server-side deployments |
| any device | `journald` | System-level logs (kernel, network) |

### WMS/OWM Stack Deployments (all on edge device hostname)

For WMS/OWM issues, query multiple deployments to trace the full call chain:

| Deployment | What it contains | When to check |
|---|---|---|
| `owm_v2` | OWM API (setInReview, operations, flows, migration) | OWM HTTP errors, operation lifecycle, transaction creation |
| `wms_server` | WMS backend (SQL validation, inventory transactions) | WMS validation errors, OLF status, inventory issues |
| `wms_interface_server` | WMS-GWM bridge (sync, task mapping) | Task-to-WMS mapping failures |
| `wms_interface_worker` | Async WMS-GWM background jobs | Background sync failures |
| `oks_server` | GWM/fleet server (task dispatching) | Task dispatch, robot assignment, bin assignment |
| `gateway` | API gateway (auth, routing) | Auth failures, HTTP-level errors |
| `oks_station_*` | Station controller (per station ID) | Station verification, picking flow |
| `oks_station_ui_*` | Station UI frontend | Station display/interaction issues |

**Usage**: If the ticket says "oksbot69 had an error", query Loki with `{hostname=~"oksbot.?69", deployment_name="oks_bot_69"}`. If the ticket says "station-nx-daiba01", query with `{hostname=~"station.?nx.?daiba.?01", deployment_name=~"oks_station.*"}`.

## Hostname Disambiguation

Ticket device names do not always match Loki labels exactly. Common mismatches:

| Ticket says | Loki might have | Pattern |
|---|---|---|
| `oksbot69` | `oksbot69`, `oksbot-69`, `oksbot_69` | Number separator varies |
| `oksbot-nx-daiba15` | `oksbotdaiba15`, `oksbot-daiba15` | `nx-` prefix sometimes dropped |
| `station1` | `station01`, `station-01` | Zero-padding and separators |
| `bec-nx-daiba01` | `becdaiba01`, `bec-daiba01` | Same `nx-` prefix issue |

**Always use regex matching on the first query:**

```logql
{hostname=~"oksbot.?69"}
```

The `.?` handles dash/underscore/nothing between segments.

**If empty results, broaden:**

```logql
{hostname=~".*oksbot.*69.*"}
```

**If still empty, discover available hostnames:**
Use `list_loki_label_values` with `label_name="hostname"` and the ticket's time range to see what hostnames exist. Then match manually.

## Environment UUID Lookup

Known UUIDs (try first). Fall back to `list_datasources` if these fail.

| Product/Context | Environment UUID | Grafana Instance |
|---|---|---|
| OKS (prod) | `d2f812f6-54b1-4866-b807-9c0ee014a0b3` | oks-dashboards.rapyuta.io |

**Default**: Most `Oks` project tickets use the OKS prod environment.

**Fallback**: If known UUID fails or ticket is from a different environment:
1. Extract `var-environment` from the ticket's Grafana URL if available
2. Call `list_datasources` → find by type (`loki`, `tempo`, `prometheus`) → match by name

## Loki Analysis Workflow

This section contains the complete 6-step Loki analysis workflow, the jump protocol execution details, and supporting guidance. Referenced from SKILL.md Phase 3.

Use `OKS_LOG_REGEX` from SKILL.md for all queries in Steps 3, 4, and jump protocol.

### Step 1 — Stats check

`query_loki_stats({hostname=~"<robot>"}, incident time range)` — returns stream/entry/byte counts. Zero entries → broaden hostname regex or expand time window.

### Step 2 — Pattern discovery

`query_loki_patterns({hostname=~"<robot>"}, incident time range)` — returns patterns with occurrence counts. **Gotcha: `logql` param must be a stream selector only** (e.g., `{hostname=~"oksbot69"}`). No `|~` line filters, no `| json`, no aggregations — the pattern ingester rejects them silently. Look for high-count ERROR/WARN patterns and known error signatures (NAV_BAD, motor, BEC, etc.).

**Step 2b — Baseline comparison**: Run `query_loki_patterns` for the same duration 24h earlier. Patterns present in incident but absent from baseline → anomalous. Significantly higher counts → spike.

### Step 3 — Spike detection

`count_over_time({hostname=~"<robot>"} |~ "OKS_LOG_REGEX" [5m])` — run via `query_loki_logs` with `queryType="range"` and `stepSeconds=300`.

**Important**: Include INFO-level keywords (BEC, motor, lifter, etc.) alongside error/warn/fatal. Critical robot events (`skipMotorRecoveryUnderBEC`, `"Robot powered by aux voltage"`, `RaiseLifter`/`LowerLifter`, `clearEnforcedPayloadState`) are logged at INFO level.

### Step 4 — Targeted raw log fetch

Fetch raw logs only for narrow windows (+/- 2 min around spike): `query_loki_logs({hostname=~"<robot>"} |~ "OKS_LOG_REGEX", narrow window, limit=100)`.

**Sensorbar calibration extraction**: If sensorbar issues suspected, also query: `|~ "(?i)Succcess brightness|black_threshold|white_threshold|calibration data written|brightness.?level|outside.?configured.?threshold|uncalibrated.?sensorbar|gpio_i2c_configuration"`. Compare per-bar threshold values — an outlier (e.g., one bar at 629 vs others at 458-565) indicates hardware degradation.

**Critical sensorbar log to never miss**: `"Sensorbar brightness levels (255) are outside configured thresholds (150 to 200). Assuming uncalibrated sensorbar."` — indicates registers need resetting via `sensorbar_gpio_i2c_configuration.py`. Different failure mode from "empty IR measurement vector" — don't conflate.

### Step 5 — Duration signal chase (expand window to find triggering event)

Log lines often contain **duration or elapsed-time values** that point to an event far earlier than the search window. Examples:
- `"Max drop rate: 2959.5 seconds"` → nav controller went silent 2959s ago
- `"cmd_vel_navigation drop"` with a large elapsed value
- `"last seen X seconds ago"`, `"timeout after X ms"`, `"silent for X minutes"`
- `"uptime: X seconds"` (low uptime = recent restart — what caused it?)

**When you see a duration signal:**
1. Compute the originating timestamp: `current_log_timestamp - duration_value`
2. Query Loki for a +/- 2 min window around that computed timestamp
3. Use `OKS_LOG_REGEX` (the canonical regex defined in SKILL.md) — it already includes INFO-level keywords like BEC, motor recovery, lifter, sensorbar, etc.

This is critical because the **triggering event** (e.g., a BEC visit causing a collision at 03:15Z) may be 30–60 minutes before the **visible symptom** (e.g., robot halt at 04:10Z). Without chasing the duration signal, you only see the downstream effects.

### Step 6 — Reboot detection and return-to-service check

When the log timeline shows a **complete log gap** (all sources silent — app, journald, kernel) followed by a **full OS boot sequence** (kernel boot, systemd startup, Docker container recovery), this is a reboot event. Characterize it:

1. **Gap duration**: Time between last pre-gap log and first kernel boot log
2. **Graceful vs abrupt**: Look for pre-gap shutdown signals:
   - Graceful: `systemd` stop jobs, `docker stop`, `roslaunch shutdown`, `SIGTERM` handlers
   - Abrupt: No shutdown logs, Docker reports "error locating sandbox id" on restart (containers not cleanly stopped)
3. **Crash indicators**: Check for OOM killer (`oom_reap`), kernel panic (`kernel panic`), segfault (`segfault at`), watchdog (`watchdog`)
4. **If abrupt with no crash indicators** → **hardware power event**. Flag in synthesis: "Power loss cause not determinable from logs — possible causes include power supply failure, battery depletion, operator-caused power cut, or hardware watchdog reset. Requires operator input."
5. **Return-to-service delay**: After detecting reboot, check how long until the robot returns to fleet:
   - Query Tempo for the first `LbcStatus` trace with `currentMode=Automatic` after the reboot
   - Or query Loki for the server acknowledging the robot back online (`Published localization message for agent`)
   - If the gap between "OS up" and "back in fleet" is >30 minutes, flag it — this indicates manual intervention was needed or a secondary error blocked recovery

**Real example:** Robot rebooted at 01:27Z, container up at 01:29Z, but didn't return to service for ~10 hours. The delay was caused by `LBC_ROBOT_ON_DISABLED_TILE` after reboot + operator battery replacement.

### Sticky Jump-Scoping Protocol — Execution Details

This section covers the jump loop mechanics and evidence ledger. Trigger conditions and the synthesis gate are defined in SKILL.md Phase 3.

**Jump loop (run up to 3 iterations):**
1. Set `symptom_ts` = timestamp of the strongest downstream symptom (timeout, MA, offline).
2. Compute `anchor_ts`:
   - If duration value exists: `anchor_ts = symptom_ts - duration`.
   - If no duration value: fallback back-jumps from `symptom_ts`: `-5m`, then `-15m`, then `-30m`.
3. Query Loki around `anchor_ts +/- 2m` using `OKS_LOG_REGEX` (the canonical regex defined in SKILL.md).
4. If a plausible trigger is found, stop loop and mark `root_event_ts`.
5. If not found, continue to next jump iteration.

**Evidence ledger (required before synthesis):**
Record each jump as a compact log:
- `jump_n`, `symptom_ts`, `anchor_ts`, `window`, `query`, `key evidence or none`.


Time ranges: use ticket's Grafana URL range for Steps 1-3, narrow to +/- 2 min for Steps 4-5, compute from duration values for Step 5 chase. If no Grafana URL, fall back to `Custom.TimeofOccurrence` +/- 30 min for steps 1-3, +/- 2 min for steps 4-5.

### Fallback: Template Novelty via loki_novelty.py

If `query_loki_patterns` returns empty (pattern ingester requires `pattern_ingester.enabled: true` in Loki config — off by default, including on Grafana Cloud), use `loki_novelty.py` for **context-light** statistical novelty detection:

```bash
python3 references/loki_novelty.py \
  --logql '{hostname="<edge>", deployment_name="<deployment>"}' \
  --incident-start <RFC3339> \
  --incident-end <RFC3339>
```

This script queries Loki directly (bypasses MCP, no LLM context consumed), downloads up to 5000 entries per window (vs MCP's 100-entry limit), auto-selects a 24h-prior baseline, and runs template novelty locally. The LLM only reads the compact JSON result.

**Requires** `GRAFANA_URL` and `GRAFANA_SERVICE_ACCOUNT_TOKEN` env vars (same as the Grafana MCP server).

**Output signals:**
- **`novel_templates`** — ERROR/WARN templates in incident but absent from baseline. Zero false positives between normal periods. A deadlock or any novel error is the only signal.
- **`spiked_templates`** — ERROR/WARN templates present in both windows but count >= 5x baseline. Catches lock contention storms where the same error repeats.
- **`novel_modules`** — Python logger names (e.g., `rapyuta_owm.api.exceptions`) that never fire during normal operation. Independent confirmation of unusual code paths.
- **`novel_deployments`** — New deployment/service names appearing = unexpected restart or new component.

**This is the primary statistical method for WMS/OWM log analysis.** Volume-based anomaly detection misses low-volume novel errors like deadlocks (2-3 lines in a quiet window). Template novelty catches any error pattern not seen in the baseline, regardless of volume.

**Apply to ALL WMS/OWM deployments** — not just robot hostnames. When the ticket involves WMS/OWM, run on `wms_server`, `owm_v2`, and `wms_interface_server` deployment streams.

**Validated on production**: alps-narita-001 OWM deadlock (2026-03-18). Script fetched 1,372 incident + 3,736 baseline entries, surfaced 8 novel deadlock templates + 1 novel module (`rapyuta_owm.api.exceptions`) with zero false positives.

For additional spike detection, also use Step 3 + a broader `query_loki_logs` fetch with limit=100 and manual pattern inspection by the LLM.
