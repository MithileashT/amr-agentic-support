# Scan Mode Phases

## Scan Entry: Download Artifacts (only when entering scan mode)

**This section runs only if `--scan` was specified or scout escalated.** Check scan prerequisites first:

| What | Where | How to get |
|---|---|---|
| Rapyuta token + org + project | `rio auth login` → `~/.config/rio-cli/config.json` | See project selection below |
| `rosbags` | `pip install rosbags` | Pure Python, no ROS needed |
| Docker (DB analysis only) | `docker` CLI | `sudo usermod -aG docker $USER` |

```bash
python3 -c "import rosbags; print('rosbags:ok')" 2>&1
```

### Project Selection for Downloads

The `rapyuta_download.py` script reads `organization_id` and `project_id` from the rio CLI config (`~/.config/rio-cli/config.json`). The gaapiserver API requires both as HTTP headers.

**If downloads fail with "organization header must not be empty":**
1. List available projects: `rio project list`
2. Select the site's project: `rio project select <project-name>` (e.g., `dhl-kashiwa-001`)
3. Verify: `cat ~/.config/rio-cli/config.json | python3 -c "import json,sys; c=json.load(sys.stdin); print(c.get('organization_id',''), c.get('project_id',''))"`

The project must match the site in the ticket. If unsure, `rio project list` shows all available projects.

Then download in parallel where possible:

1. **Download attachments** (background):
   ```bash
   python3 references/ado_download.py <work_item_id> --out attachments/<work_item_id>
   ```

2. **When attachments done → download device files** (needs `links.txt`):
   - Primary: `rio device uploads download <DEVICE> <FILE>`
   - Fallback (with full error capture):
     ```bash
     python3 references/rapyuta_download.py \
       --file attachments/<id>/links.txt \
       --out attachments/<id>/downloads \
       2>&1 | tee attachments/<id>/download_errors.log
     EXIT=$?; echo "Exit: $EXIT" >> attachments/<id>/download_errors.log
     ```
   - Rosbag extract (with error capture):
     ```bash
     tar xf <file> --wildcards '*.bag' \
       2>&1 | tee attachments/<id>/extract_errors.log
     EXIT=$?; echo "Exit: $EXIT" >> attachments/<id>/extract_errors.log
     ```

3. **Prepare artifacts:**
   ```bash
   python3 references/prepare_artifacts.py attachments/<work_item_id>
   ```

Then proceed to DB analysis (Scan Phase 1), rosbag analysis (Scan Phase 2), site config (Scan Phase 3) as scoped.

### Slack Context (low-priority supplement — any mode, AFTER Grafana hard gate)
**Slack MCP fallback**: When `slack_get_channel_history` misses the thread
(common for threads >2 weeks old), run:
```bash
python3 references/slack_thread_fetcher.py \
  --url "<url_from_ticket>" \
  --out attachments/<id>/slack_thread.txt
```

## Rosbag Download from Console URLs

**When `ticket_packet.yaml` contains `rosbag_links[]`** (populated in Phase 1 from the Slack engineering support thread scan), download the files before entering Phase 4 rosbag analysis.

### Download via rapyuta_download.py

```bash
# Single console URL
python3 references/rapyuta_download.py \
  --console-url "https://console.rapyuta.io/devices/<device_id>/manage?org=<org>&p=<project>&logId=<log_id>" \
  --out attachments/<id>/downloads/

# Multiple console URLs (repeat --console-url for each)
python3 references/rapyuta_download.py \
  --console-url "<url1>" \
  --console-url "<url2>" \
  --out attachments/<id>/downloads/
```

### Extract .bag from .tar.xz

```bash
cd attachments/<id>/downloads/
tar xf <filename>.tar.xz --wildcards '*.bag' \
  2>&1 | tee ../../extract_errors.log
EXIT=$?; echo "Exit: $EXIT" >> ../../extract_errors.log
```

### Validation before download

For each `rosbag_links[]` entry, verify:
1. `validated: true` — both robot name and time coverage checks passed in Phase 1
2. `robot_match: true` — filename contains the ticket's robot name
3. `time_coverage: true` — filename time range covers the incident timestamp

Skip entries where `validated: false` — log the skip reason to `ERRORS.md`.

### After download → Phase 4 log-rosbag activates

Once `.bag` files are extracted, the `log-rosbag` agent runs the full rosbag-rca 9-step pipeline (see `rosbag-rca/SKILL.md`).

## After fetching Slack thread — parse artifact links

**Note:** Phase 1 already scans the engineering support thread for console URLs (stored as `rosbag_links[]` in `ticket_packet.yaml`). This section applies to Slack threads fetched in Phase 6 that may contain ADDITIONAL artifact links not found in Phase 1.

Scan every message for rapyuta console download URLs matching:
  https://console.rapyuta.io/devices/*/manage?*logId=fileupload-*

For each URL found:
1. Extract the filename from the URL `logId` param or the link text
   e.g. `amr08-szk-kse-001-2026_03_23_13_22_21-2026_03_23_14_37_21.tar.xz`
2. Check if the filename contains the robot name from the ticket (e.g. `amr08`)
3. Check if the time range in the filename covers the incident timestamp
   Format: `YYYY_MM_DD_HH_MM_SS` start/end in filename
4. If both match AND not already in `rosbag_links[]` from Phase 1 → flag as HIGH PRIORITY artifact, log to DIAGNOSTIC_SUMMARY
5. Do NOT silently skip — if found but not downloading, explicitly note:
   "Rosbag available but not fetched: <filename>"

**Gating check: Phases 3 (Loki) and 4 (Tempo) must have completed before reading Slack.** See SKILL.md — HARD GATE: Grafana Before Slack. If Grafana phases were skipped (e.g., simulation site), document the skip reason.

Slack is a low-priority supplement — never let it bias independent analysis. Check only after Grafana analysis is complete and either inconclusive or needs verification. Run in a subagent. If unavailable, note URLs and continue.

Trust telemetry over Slack conclusions; present both perspectives when they conflict. Label Slack-sourced findings as "Operational Context" in the comment, never in "Loki Log Timeline" or "Findings".

## Scan Phase 1: Analyze DB Dump

**DB dump is MANDATORY for state-related tickets.** Any ticket involving operation state (stuck IN_REVIEW, wrong status), DAS slot state (wrong assignment, stuck ASSIGNED/COMPLETE), or WMS data state (wrong container/order status) — DB analysis is required evidence, not optional. Loki/Tempo shows what *happened*; the DB shows what the state *actually is*. Example: #97219's Loki/Tempo analysis concluded "slot reuse because to_dest_data cleared by OWM." The DB dump showed slot *toggling* between slots 13 and 16 with `to_dest_data` present — the original hypothesis was wrong.

For other ticket types (robot errors, fleet issues, UI, mobile): only if component scoping points to a DB-related component. Come back if initial analysis suggests a data-layer problem.

### Postmortem Snapshots (fast path — no Docker needed)

If `prepare_artifacts.py` classified files as `postmortem` or `snapshots`, try the snapshot path first — it's faster than loading a full DB dump and doesn't need Docker:

```bash
python3 references/load_snapshot.py <postmortem_dir>
```

This summarizes WMS container descriptors (dimensions, partitions, cardinality), OWM operations (by kind/status), and OWM flows. Sufficient for many WMS/OWM tickets. Only fall through to the full DB dump if snapshot data is insufficient.

### Test Case CSVs

If `prepare_artifacts.py` found CSV files in the artifacts (item_master, inventory, containers), analyze them:

```bash
python3 references/analyze_csv.py <directory> [test_case_prefix]
```

Useful for QA tickets with test data — shows item dimensions/volumes, per-container/per-partition inventory fill, and container definitions.

### Postmortem Application & Database Log Analysis

**If `prepare_artifacts.py` found log files**, read them for application errors and database-level evidence. This is critical for simulation tickets (no Loki) and supplements Loki for production tickets.

**Priority order:**
1. **PostgreSQL container logs** (`postgres*.log`, `pg*.log`, `db*.log`) — contain deadlock DETAIL blocks, lock timeout messages, and crash recovery info that application logs miss. See `db_guide.md` — "PostgreSQL Deadlock Log Format" for what to extract.
2. **OWM/WMS application logs** (`owm*.log`, `wms*.log`, `server*.log`) — asyncpg exceptions, HTTP 500s, SQL function errors.
3. **Station logs** (`station*.log`) — picking flow errors, DAS state issues.

**Template novelty detection on postmortem logs:**

For simulation tickets (no Loki baseline available), any ERROR/WARN is potentially novel. Convert postmortem logs to JSONL and run:
```bash
# Convert raw log file to JSONL (one JSON object per line)
python3 -c "
import json, re, sys
for line in open(sys.argv[1]):
    line = line.strip()
    if not line: continue
    # Extract timestamp if present (ISO8601 or common log format)
    m = re.match(r'\[?\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}', line)
    ts = m.group(0).replace('[','') if m else '2000-01-01T00:00:00'
    print(json.dumps({'timestamp': ts, 'message': line}))
" postmortem_app.log > /tmp/incident.jsonl

# No baseline available (simulation) — use empty file as baseline
echo -n > /tmp/empty_baseline.jsonl
cat /tmp/incident.jsonl | python3 references/log_anomaly.py --baseline /tmp/empty_baseline.jsonl
```

For production tickets where Loki has data, fetch a 24h-prior baseline window and the incident window, convert both to JSONL, then:
```bash
cat /tmp/incident.jsonl | python3 references/log_anomaly.py --baseline /tmp/baseline.jsonl
```

Novel ERROR/WARN templates in the output are the primary signal — these are error patterns not seen in normal operation.

### Full DB Dump (heavy path)

Read `references/db_guide.md`. Use entity IDs from Loki logs to target queries. Subagent loads dump (`python3 references/load_db.py <dump.sql>`), runs SQL, returns results. Tear down with `--stop`.

Hand off: **findings summary only** (not raw query output).

## Scan Phase 2: Analyze Rosbags

**Scan mode only** — requires downloaded bag files. Rosbags are the heaviest data source — run last, after Loki/Tempo/DB have narrowed the scope.

Read `references/rosbag_guide.md`. Use Loki timeline (Phase 3) and Tempo findings (Phase 4) to narrow scope — focus on bag files covering the incident window, skip bags outside the relevant time range. Subagent runs rosbag reader against specified bags/topics/time window.

### ML Anomaly Detection on Rosbag Logs

The `log_anomaly.py` script (Scan-mode offline analysis tool) can process rosbag `/rosout` and `/rosout_agg` messages. These contain timestamped log messages from every ROS node — ideal for Drain3 template mining.

Use the Python template from `references/rosbag_guide.md` to extract `/rosout` messages, then pipe through the anomaly detector:

```bash
python3 references/log_anomaly.py --window-size 5 < extracted_rosout.jsonl
```

This is especially valuable when:
- Loki logs are unavailable or sparse for the incident window
- You need node-level granularity (rosbag `/rosout` includes the originating ROS node name)
- The robot was offline/disconnected and logs weren't shipped to Loki

The ML pass on local logs complements the Loki ML pass — Loki has server-side logs, rosbags have on-robot logs. Running anomaly detection on both gives the fullest picture.

Hand off: **findings summary with key timestamps and error messages**.

## Scan Phase 3: Site Config Lookup

**Scan mode.** The goal is to understand what configuration was active on the site — explains *why* certain codepaths were active and guides where to look in code.

**Requires**: `rr_oks_deploy` repo in the OKS repos checkout (at `$OKS_REF/rr_oks_deploy`). If missing, clone it:
```bash
git clone git@github.com:rapyuta-robotics/rr_oks_deploy.git $OKS_REF/rr_oks_deploy
```
Use latest main branch (deploy repo tracks deployment state, not release versions).

### What to look up by ticket type

| Ticket type | Config files to read | What to check |
|---|---|---|
| DAS / picking / station | `configs/station/config_*.yaml` | DAS shelf type, slot counts, button themes, scanner config |
| DAS / picking / station | `configs/owm/bootstrap_csvs/stations.csv` | Station definitions, capabilities |
| Bin routing / fleet | `configs/server/bin_keeper*.yaml`, `bin_assigner.yaml` | L2 region sizes, occupancy thresholds, assignment strategy |
| OWM / operation lifecycle | `configs/owm/` | OWM bootstrap, feature flags (batch_completion_notification, etc.) |
| WMS / inventory | `values.source.yaml` `image_tags` section | WMS version pins, interface versions |
| All tickets | `values.source.yaml` | `deployment_version`, `image_tags` overrides, `common` section (no_robots, features) |

Based on findings, decide what config to look up (versions, features, overrides). Subagent runs `config_lookup.py`:
   ```bash
   # Quick overview — versions + features
   python3 references/config_lookup.py <site-name> --deploy-repo $OKS_REF/rr_oks_deploy

   # Full site config (versions, features, devices, config files)
   python3 references/config_lookup.py <site-name> --deploy-repo $OKS_REF/rr_oks_deploy --show-all

   # Filter by component
   python3 references/config_lookup.py <site-name> --deploy-repo $OKS_REF/rr_oks_deploy --component server --show-features
   ```
   For deeper lookup — read `references/config_guide.md`, then:
   - Read `sites/<env>/<site>/values.source.yaml` for feature flags and versions
   - Read `sites/<env>/<site>/configs/<component>/` for mounted config overrides
   - Read `templates/<component>/<component>.yaml` to trace which env vars map to which config keys
   - Read `configs/<component>/` for shared defaults (site configs override these)

Reason about config in light of findings — disabled features, version pins, threshold overrides all explain behavior differences from other sites.

### Version Drift Detection

Compare versions from **three sources**:
- **`versions.env`** (from `rr_oks` at the ticket's tag) — what the release intended
- **`values.source.yaml`** (from `rr_oks_deploy` for the site) — what the deploy config specified
- **`version.txt`** (from the device, in attachments) — **what was ACTUALLY running** (ground truth)

`version.txt` contains per-component versions (e.g., `owm_v2: 4.18.1`, `wms_server: 4.20.11`). This is the most authoritative source — it reflects the actual running software on the device. All three sources can differ.

If `image_tags` in `values.source.yaml` pins a component to a different version than `versions.env`, **flag the drift**. This is common — sites pin older/newer versions of individual components (e.g., WMS server pinned to `4.16.4` while everything else is at `2.9.0-rc7`).

**The device version (version.txt) wins** — that's what was actually running. If Deep Phase 2 (code search) is needed, align repos to the per-component versions from `version.txt`, not the `versions.env` tag or `values.source.yaml`.

When Loki reveals fleet/bin_keeper issues, compare site config overrides against defaults — see `references/config_guide.md` for high-impact parameters and interaction patterns. These configs interact multiplicatively; check the combination, not individual values.

Hand off: **active config context** — versions (with any drift flagged), enabled features, relevant config overrides.

## Error Trail — MANDATORY for all Scan/Deep phases

After every download, extract, or script execution, append an entry to
`attachments/<id>/ERRORS.md` using this template:

## <phase name> — <timestamp>
- Command: `<command run>`
- Exit code: <N>
- Errors: <paste stderr or "none">
- Result: SUCCESS / PARTIAL / FAILED
  - If PARTIAL/FAILED: what was attempted, what was missing

Rules:
- Append after EVERY command — do not batch at the end
- At the end of every analysis run, this file MUST exist and be non-empty
- It is the user's audit trail of what the agent attempted and what failed
- If attachments/<id>/ERRORS.md is missing → agent MUST create it before posting

Shell helper (one entry append):

    cat >> attachments/<id>/ERRORS.md << EOF
    ## Phase 4B Rosbag Download — $(date -u +%Y-%m-%dT%H:%M:%SZ)
    - Command: python3 references/rapyuta_download.py --file attachments/<id>/links.txt --out attachments/<id>/downloads
    - Exit code: ${EXIT_CODE}
    - Errors: ${ERRORS}
    - Result: ${RESULT}
    EOF

Common rosbag download failures and fixes:

| Failure                                 | Root cause                                     | Fix                                                   |
|-----------------------------------------|------------------------------------------------|-------------------------------------------------------|
| "organization header must not be empty" | rio project select not run before download     | rio project list then rio project select <site>       |
| Download OK but .bag not found          | AMR uses log dirs not .bag files               | Check attachments/<id>/downloads/ structure first     |
| rapyuta_download.py not found           | Script path wrong in devel branch              | ls references/ to verify script exists                |
| Token expired / 401                     | rio auth login not run this session            | rio auth login then re-select project                 |
| Partial download / truncated file       | Network timeout or large file                  | Re-run or request a smaller time window               |