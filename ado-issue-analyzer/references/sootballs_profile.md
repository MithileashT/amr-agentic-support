# Sootballs/AMR Product Profile

Loaded by SKILL.md when ticket is from `sootballs-rops`, `sootballs`, `IO-AMR`, or `AMR` ADO project,
or when ticket text references sootballs/AMR components.

## Identity

| Key | Value |
|---|---|
| ADO Org | `rapyuta-robotics` |
| ADO Projects | `sootballs-rops`, `sootballs`, `IO-AMR`, `AMR` |
| Product ref env var | `SOOTBALLS_REF` (default: `~/dev/sootballs_ref`) |
| Deploy repo | `sootballs_sites` |
| Deploy repo layout | `sootballs_sites/sites/<site-id>/master.yaml` |

## Grafana

| Key | Value |
|---|---|
| Grafana URL | `https://dashboards-warehouse.ep-r.io` |
| Logs dashboard UID | `DayN0oTVk` (same as OKS — shared dashboard) |
| Trace dashboard UID | **Unknown — run `search_dashboards` on first ticket** |
| Loki environment param | `var-environment=sootballs-prod-logs-loki` (named string, NOT a UUID) |
| orgId | `1` |

**Deep link template (Loki):**
```
https://dashboards-warehouse.ep-r.io/d/DayN0oTVk/logs-viewer?orgId=1
  &var-environment=sootballs-prod-logs-loki
  &var-site={site}
  &var-hostname={hostname}
  &var-deployment_name={deployment}
  &from={start_ms}&to={end_ms}
```

**`var-site` format: NO hyphen stripping.** Site IDs are already compact (e.g., `actsgm001`).
Use the value verbatim from the ticket or as-is from site resolution.

**Always extract `var-environment` from the ticket's Grafana URL if present** — it may vary
per environment (staging may use a different value).

## Hostnames (CONFIRMED)

| Device type | Hostname pattern | Loki regex |
|---|---|---|
| AMR robot | `amr01`, `amr02` ... `amrNN` (zero-padded) | `{hostname=~"amr\d+"}` |
| Edge server | `edge01` | `{hostname=~"edge.*"}` |

Disambiguation: AMR uses consistent zero-padded numbers, no separator variations.
Regex `amr.?0?{N}` only if exact match fails. Fallback: `list_loki_label_values`.

## Deployment Names (CONFIRMED — full list)

### Robot-side (on AMR hostnames amr01..amrNN)
| Deployment | Purpose |
|---|---|
| `gbc` | Global base controller — **PRIMARY robot log source. Query first for any robot issue.** |

### Edge-side (on edge01)
| Deployment | Purpose | OKS equivalent |
|---|---|---|
| `gwm` | Fleet/task dispatch | `oks_server` |
| `tasks` | Task scheduler | GWM task layer |
| `ims` | Inventory management | `wms_server` |
| `wms_interface` | WMS bridge | `wms_interface_server` |
| `auth` | Authentication | — |
| `gateway-deployment` | API gateway | `gateway` |
| `web_interface` | Web UI (SUI equivalent) | `rr_system_ui` |
| `stats_service` | Analytics | — |

### Infrastructure (edge01 — query only for infra issues)
| Deployment | Purpose |
|---|---|
| `database` | PostgreSQL engine logs |
| `redis` | Redis cache |
| `etcd_edge` | Distributed config store |
| `journald` | OS/kernel/systemd logs |
| `otel-collector-edge01` | Telemetry pipeline (check when logs missing) |
| `wlan-timeout-detector-edge01` | **WiFi watchdog — check when robot log gaps detected** |
| `logrotate` | Log rotation |

## Component Scoping (Sootballs/AMR)

| Ticket mentions... | Skip Loki? | Start with | Expand to |
|---|---|---|---|
| AMR robot error (nav, gbc, motion) | No | Loki `gbc` on `amrNN` → Tempo | Rosbag, code |
| Robot not moving / stuck | No | Loki `gbc` + Tempo | Code |
| Fleet / task dispatch | No | Loki `gwm` + `tasks` on `edge01` | DB |
| Inventory / WMS / order | No | Loki `ims` + `wms_interface` | DB |
| Auth / login failure | No | Loki `auth` + `gateway-deployment` | Code |
| UI wrong data / missing columns | **Yes** | Code search at SW_Ver | DB if data issue |
| UI behavior bug | **Yes** | Code search | — |
| WiFi / connectivity issue | No | Loki `wlan-timeout-detector-edge01` | `journald` |
| Missing data since date X | **Yes** | Code: what changed near date X at SW_Ver | — |

## Sootballs Ticket Template Fields

The Sootballs support ticket uses a different template from OKS. Map fields as follows:

| Template field | Used for |
|---|---|
| `Date and Time / 発生日時` | Grafana time window (Phase 3) |
| `SW_Ver` | Version for code checkout (Deep mode) |
| `HW_Ver` | Hardware-specific analysis context |
| `Robot_Name` | Loki `var-hostname` (e.g., `amr03`) |
| `Location` | Site zone hint (secondary to site ID) |
| `Grafana Link` | Parse `var-site`, `var-hostname`, `var-deployment_name`, `from`, `to` if present |
| `SW Setting Change` | Check `sootballs_sites` diff at that date |
| `Bug report` / `New feature` | Issue type routing hint |
| `Duplicated` | Trigger similar ticket search |

## Site Resolution for Loki Queries

Resolve `var-site` before Phase 3. Check in order — stop at first success:

### 1. Contact field (fastest — always present on support tickets)
The ADO `Contact` field contains the human-readable site name with the site ID
as the **last word**, always ending in `001`, `002`, or `003`.

Examples:
"Kao Iwatsuki kaoiwt001" → site_id = "kaoiwt001"
"Suzuki Kosai suzuki002" → site_id = "suzuki002"
"ActLogistics Singapore actsgm001" → site_id = "actsgm001"

Parse:
```python
site_id = contact_field.strip().split()[-1]
# validate: must end with 001/002/003
import re
if not re.match(r'.+00[123]$', site_id):
    site_id = None  # fall through to next step
```
Use site_id verbatim as var-site. Never strip or transform it.

### 2. Grafana URL in ticket (exact value)
Scan ticket description, comments, and any linked Slack thread for a URL containing
dashboards-warehouse.ep-r.io. Extract var-site param directly. Use verbatim.

### 3. Ticket title or description text (fuzzy)
Look for:

- Site code directly in text (e.g., actsgm001)

- `Location:` field value

- Japanese company name → fuzzy match sootballs_sites/sites/ folder names

### 4. Robot_Name field
If Robot_Name is populated (e.g., amr03): if sootballs_sites repo is cloned,
search site configs for that robot name to find the folder.

### 5. Ask user (when all above fail)
If site cannot be determined:

"I couldn't find the site ID in the ticket.
Please paste it (e.g., actsgm001) so I can query Grafana logs,
or say 'skip' to proceed with code/DB analysis only."

Wait for response before Phase 3. Do not guess — wrong site = empty Loki results.

## WiFi Drop Detection (AMR-specific — overrides OKS Step 6 reboot detection)

AMR robots are WiFi-connected. A log gap does NOT automatically mean reboot/power loss.

**When a robot log gap is detected:**
1. Query `wlan-timeout-detector-edge01` on `edge01` for the gap window
2. Look for disconnection events matching the AMR hostname
3. **WiFi drop** = gap + wlan-timeout events, NO kernel boot in `journald`
4. **Reboot/power loss** = gap + kernel boot sequence in `journald`
5. **Unknown** = gap + no wlan events + no boot → flag: "Connectivity or power loss — requires operator input"

Include WiFi drop findings in the comment under "Operational Context", not "Root Cause" —
a WiFi drop is infrastructure, not a software bug.

## MANDATORY: Read Site Config Before Any Analysis (ALL modes)

Step 1: Clone/pull sootballs_sites to latest master

Step 2: cat sites/<site_id>/master.yaml — full file

Step 3: Extract and record workflow_flags, feature_toggles, sw_version, operational_mode, custom_overrides → save to attachments/<id>/site_config_<site_id>.txt

Step 4: Hard rule — every behavioral observation MUST be interpreted against site config before concluding bug vs expected. Explicit examples of flags that caused past misclassifications (print order, skip_label_verification_on_unload, induction_required, batch_completion_notification)

If unavailable: mark ALL conclusions as PROVISIONAL, log in ERRORS.md, surface in ADO comment as a "Config Gap" warning

## gbc Fallback Rule

If gbc Loki query returns 0 entries for an AMR for the full incident day:
1. Do NOT conclude "robot was idle" — this is ambiguous
2. Immediately check Slack thread and ticket for rapyuta console rosbag URLs
3. If rosbag URL found → Phase 4B (rosbag inspection) is MANDATORY, not optional
4. If no rosbag URL → explicitly ask in ticket comment:
   "gbc logs unavailable in Loki for {hostname} on {date} on this date. 
    Please share rosbag or confirm if robot was powered off."

## AMR Log Regex

```
AMR_LOG_REGEX = "(?i)error|warn|fatal|lbc|gbc|nav|navigation|localization|collision|estimator|motor|recovery|disconnect|timeout|fallback|restart|oom|segfault|watchdog|task.*fail|routing.*fail|amr.*error|fleet.*error|inventory.*error|order.*fail|wifi|wlan|wireless"
```

Expand this as real AMR log patterns are discovered from tickets.

**spidermon WiFi status logs are INFO noise** — `level=INFO msg=Status rssi=...` 
lines are healthy heartbeats from `wlan-timeout-detector-edge01`. 
Do NOT count them as failures even if the Loki query labels them under a failure bucket.
Only flag spidermon if `fail_count>0` or `ping_ok=false` or `state!=completed`.

## Repo Map (Deep mode)

Main release: `rr_sootballs` (equivalent of `rr_oks`)

```yaml
SOOTBALLS_TAG:        {dir: rr_sootballs,              prefix: ""}
SOOTBALLS_IMS_TAG:    {dir: sootballs_ims,             prefix: ""}
SOOTBALLS_TASKS_TAG:  {dir: sootballs_tasks,           prefix: ""}
SOOTBALLS_WMS_TAG:    {dir: sootballs_wms_interface,   prefix: ""}
IO_AMR_TAG:           {dir: rr_io_amr,                 prefix: ""}
AMR_GWM_TAG:          {dir: rr_amr_gwm,               prefix: ""}
AMR_AUTH_TAG:         {dir: rr_amr_auth,               prefix: ""}
SYSTEM_UI_TAG:        {dir: rr_system_ui,              prefix: ""}
# Submodules inside rr_io_amr (init after clone):
# rr_navigation, rr_amr_common, rr_amr_behaviors, rr_localization,
# rr_perception, rr_lbc, rr_gbc, rr_amr_routing, rr_amr_gwm_interface
```

## Scan Mode Notes

- Artifact downloads: Same `gaapiserver` shared URLs — `rapyuta_download.py` works unchanged
- `rio project select <site-project>` still required before downloading
- DB dumps: PostgreSQL — `load_db.py` works (confirm table names differ from OKS)
- Rosbags: AMR robots run ROS — `rosbags` lib applies

## Known Unknowns (fill from first tickets)

- [ ] Tempo trace dashboard UID on `dashboards-warehouse.ep-r.io` — run `search_dashboards`
- [ ] Tempo span attribute names for AMR — run `tempo_get-attribute-names`
- [ ] DB table names in `ims` (OKS uses `rapyuta_wms` / `rapyuta_owm`)
- [ ] `sootballs_sites` folder structure — confirm `sites/prod/<site>/values.source.yaml`
- [ ] LBC error code mapping in AMR context (`rr_lbc` shared — likely same as OKS)
- [ ] Site name → site ID mapping table (populate as tickets come in)

## MANDATORY: Site Config Resolution (ALL modes — Step 0 before everything)

Every Sootballs/AMR ticket analysis MUST complete this BEFORE Loki, Tempo, code, or
any hypothesis. Each site has a unique branch in sootballs_sites; each config layer
has different authority. Without this, all behavioral conclusions are guesses.

---

### The Config Layer Stack (understand this first)

    ┌─────────────────────────────────────────────────────────┐
    │  LAYER 1: master.yaml       ← human-readable site config │
    │    sootballs_sites/sites/<site_id>/master.yaml           │
    │    Defines: version, workflow flags, print/scan/load     │
    │    behaviour, robot list, docker tags, IMS, printers     │
    │                                                          │
    │  LAYER 2: param.yaml (generated)   ← actual AMR params  │
    │    sootballs_sites/sites/<site_id>/param.yaml            │
    │    This is what the AMR ROS nodes ACTUALLY receive.      │
    │    Contains: tote_scanning_at_load, workflow_options,    │
    │    alica_base config, navigation params per AMR          │
    │    ← THIS IS THE SOURCE OF TRUTH for runtime behavior    │
    │                                                          │
    │  LAYER 3: covered_by_master.yaml   ← mapping layer      │
    │    Shows which param.yaml fields are owned by master.yaml│
    │    vs set independently. Use to trace: if param value    │
    │    looks wrong, check if it's in covered_by_master list  │
    │                                                          │
    │  LAYER 4: template/version/<sw_ver>/master_schema.json   │
    │    JSON schema for master.yaml for that SW version.      │
    │    Use to understand: valid values, defaults, required   │
    │    fields for the site's pinned SW version               │
    └─────────────────────────────────────────────────────────┘

**Key insight:** master.yaml is what humans edit. param.yaml is what actually runs.
Always read BOTH. If they seem inconsistent, covered_by_master.yaml explains why.

---

### Step 1 — Identify site branch (from ticket)

Site name is always the sootballs_sites branch name. Extract from:
- ADO ticket "Contact" field (e.g., skourw001, ntuszo001)
- Grafana dashboard URL (loki var-site)
- Slack thread or ticket title (site code format: `[a-z]{2,3}[a-z]{2,3}[a-z]{3}[0-9]{3}`)

Set: `SITE_ID=skourw001` (example)

---

### Step 2 — Pull the site branch (NOT master)

    SOOTBALLS_REF=${SOOTBALLS_REF:-~/dev/sootballs_ref}
    SITES_REPO=$SOOTBALLS_REF/sootballs_sites

    # Clone if missing
    if [ ! -d "$SITES_REPO" ]; then
      git clone git@github.com:rapyuta-robotics/sootballs_sites.git "$SITES_REPO"
    fi

    cd "$SITES_REPO"

    # IMPORTANT: checkout the SITE BRANCH, not master
    # Each active site has its own branch (e.g., skourw001, ntuszo001)
    git fetch origin
    git checkout "$SITE_ID"
    git pull origin "$SITE_ID"

    # Confirm the config files exist
    ls sites/$SITE_ID/

Expected files: `master.yaml`, `param.yaml`, `covered_by_master.yaml`

If the site branch doesn't exist, try: `git branch -r | grep $SITE_ID`
If still missing: site may be in stag/sim — check ticket environment tag.

---

### Step 3 — Read master.yaml first (human config intent)

    cat "$SITES_REPO/sites/$SITE_ID/master.yaml"

Extract and record these fields (save to `attachments/<id>/site_config_<SITE_ID>.txt`):

    # Identity
    common.version           → SW version pinned at this site (cross-check ticket SW_Ver)
    common.time_zone         → site timezone (for log timestamp interpretation)
    robot.generation/version → AMR hardware gen (gen2/gen3, v1/v3/v3_xl_ext etc.)
    device.amr               → list of AMR names at this site

    # Workflow flags (HIGH IMPACT — controls what behaviors run)
    workflow.picking               → picking workflow enabled?
    workflow.induction             → induction workflow enabled?
    workflow.replenishment         → replenishment workflow enabled?
    workflow.transport             → transport workflow enabled?

    # Print config (HIGH IMPACT)
    print.enable                   → is label printing on?
    print.by_RR                    → RR-managed printing?
    print.order_on_assignment      → print at order assignment time?
    print.location                 → "none" | "amr" | "loading_zone"
    print.printer[]                → printer name, location (region:load_X), deviceURI

    # Scan config (HIGH IMPACT)
    scan.label                     → label scanning enabled?
    scan.tote.picking.load         → tote scan required at LOAD? ← KEY FLAG
    scan.tote.picking.unload       → tote scan required at UNLOAD?

    # Guide screens
    guide.picking.loading          → loading guide screen shown?
    guide.picking.picking_at_spot  → picking guide screen shown?
    guide.picking.unloading        → unloading guide screen shown?

    # User identification
    user.identification.enable     → user ID required?
    user.identification.picking.load_unload → user ID at load/unload?

    # Docker tag overrides
    docker.tag.*                   → any pinned non-default SW versions per service

---

### Step 4 — Read param.yaml (what actually runs on the AMR)

    cat "$SITES_REPO/sites/$SITE_ID/param.yaml"

This is the generated ROS parameter file. Look specifically at `workflow_options`
inside the `alica_base` section (nested under `amr1:` or the relevant AMR):

    # Critical fields in param.yaml → workflow_options block:
    workflow_options:
      tote_scanning_at_load       ← THE KEY FLAG. false = no scan, auto-progress
      tote_scanning_at_unload     ← unload scan gate
      order_scanning              ← order barcode scan required?
      order_printing              ← order-level printing?
      print_order_on_assignment   ← print at assignment vs at load
      picking_loading_print_location → where print fires: none/amr/loading_zone
      guide:
        loading / picking / unloading / induction_load etc.
      load_unload_user_identification
      induction_load_user_identification

Also extract from param.yaml for navigation/hardware issues:
    shelf_backoff_distance_front/side
    dynamic_picking (and distance params)
    tray_autounlock
    enable_tray_ejection

---

### Step 5 — Check SW version schema for context

    SW_VER=$(grep 'version:' "$SITES_REPO/sites/$SITE_ID/master.yaml" | head -1 | awk '{print $2}')
    cat "$SITES_REPO/template/version/$SW_VER/master_schema.json" | python3 -m json.tool | less

Use the schema to understand:
- Default values for any field not set in master.yaml (schema `default` field)
- Valid enum values for string flags
- Which fields are required vs optional
- If a field isn't in master.yaml AND has a schema default, the default applies

---

### Step 6 — Config-based classification decision gate

Apply BEFORE any bug/behavior conclusion:

    IF param.yaml tote_scanning_at_load = false:
      → Print/label before loading screen      = EXPECTED BEHAVIOR
      → IMS called without waiting for picker   = EXPECTED BEHAVIOR (by design)
      → No LOAD_SCAN_PRINTOUT user interaction  = EXPECTED BEHAVIOR
      → Conclusion: "Config-controlled. Confirm tote_scanning_at_load=false is
                    intended for <site_id> with site owner."

    IF print.by_RR = true AND print.order_on_assignment = true:
      → Label printed at task assignment time, before AMR arrives = EXPECTED

    IF guide.picking.loading = false:
      → No loading guide screen shown to picker = EXPECTED

    IF workflow.induction = false:
      → 422 on induction endpoint              = EXPECTED (feature disabled)

    IF a behavior matches a config value → classify as:
      "Config-controlled expected behavior — defect classification requires
       confirming intended config value with site owner."

    IF behavior CONTRADICTS config → classify as:
      "Confirmed bug — config says X, system did Y."

    NEVER write "race condition", "missing gate", or "code bug" without first
    ruling out the behavior is config-controlled.

---

### Step 7 — Save and reference in analysis

Write all extracted values to: `attachments/<id>/site_config_<SITE_ID>.txt`
Format:

    SITE: skourw001
    BRANCH: skourw001 (pulled: 2026-03-25)
    SW_VERSION: 3.5.2-rc2
    TZ: Asia/Tokyo
    ---
    tote_scanning_at_load: false      ← SOURCE: param.yaml
    scan.label: true                  ← SOURCE: master.yaml
    print.enable: true                ← SOURCE: master.yaml
    print.by_RR: true                 ← SOURCE: master.yaml
    print.order_on_assignment: true   ← SOURCE: master.yaml
    guide.picking.loading: false      ← SOURCE: master.yaml
    workflow.induction: true          ← SOURCE: master.yaml
    ...

Every Loki/Tempo observation in the analysis MUST reference this file.

---

### What to do if sootballs_sites is not available / branch missing

    ⚠️  SITE CONFIG UNAVAILABLE — sootballs_sites not cloned or branch missing.
    ALL behavioral conclusions in this analysis are PROVISIONAL.
    Must validate against master.yaml + param.yaml for <site_id> before
    closing ticket classification.

Log in ERRORS.md. In ADO comment, add a "Config Gap" warning block:
    ⚠️ Config not verified — conclusions provisional until site branch reviewed.

---

### Postmortem Example — ADO #97885 (skourw001, 2026-03-25)

**What the agent said:** Race condition bug — IMSCreateLabel fires 9.4s before
loading screen. Recommended code fix to gate IMS call behind WaitForPicker.

**What param.yaml said:**
    workflow_options:
      tote_scanning_at_load: false

**What actually happened:** With scanning disabled, system design intentionally
auto-progresses through ScanPrintout without waiting for UI. The 9.4s gap is the
picker-wait window — by design. Telemetry was correct; classification was wrong
because param.yaml was never read.

**Correct conclusion:**
    Classification: Expected Behavior (not a bug)
    Defect question: "Is tote_scanning_at_load=false the intended setting?"
    → Confirm with site owner. If yes → close as By Design.
    → If no → bug is the wrong config value, not the code.