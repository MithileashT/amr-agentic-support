---
name: issue-analyzer
description: "End-to-end OKS issue analysis from just a ticket ID. Orchestrates 15 specialized agents through a 10-phase pipeline with 3 halt gates. Use when you have an ADO work item to investigate — fetches ticket, queries Grafana logs/traces, reads Slack threads, traces code, formulates hypotheses with adversarial review, generates RCA report, posts findings to ADO, and tags the responsible squad."
---

# Issue Analyzer — v0.2.0

Give it a ticket ID. Get back a root cause analysis.

This skill orchestrates a **15-agent investigation system** through a 10-phase pipeline with 3 halt gates and domain-based routing. The `senior-support-lead` agent drives the pipeline; specialist agents handle logs, Slack, code, and impact assessment.

## Architecture

```
15 agents · 10 phases · 3 halt gates · 4 MCP servers
Pipeline: agents/pipeline.yaml
Agents:   .github/copilot/agents/*.agent.md
```

### Agent Layers

| Layer | Agents | Phases |
|-------|--------|--------|
| Coordination | senior-support-lead, senior-support-review, pipeline-debugger | 1-3, 5, 8-10, on-demand |
| Log Analysis | log-system, log-rosbag, log-db | 4 |
| Slack Analysis | slack-robot, slack-backend, slack-ops | 6 |
| Code Trace | github-robot, github-backend, github-frontend | 7 |
| Product Manager | pm-robot, pm-wms, pm-fleet | 9 |

### Domain Routing

| Domain | Log | Slack | Code | PM |
|--------|-----|-------|------|----|
| robot | log-system, log-rosbag | slack-robot | github-robot | pm-robot |
| backend | log-system, log-db | slack-backend | github-backend | pm-wms |
| fleet | log-system | slack-ops | — | pm-fleet |
| frontend | log-system | slack-ops | github-frontend | pm-fleet |
| mixed | all | all | all | all |

## Sub-Skills

This skill delegates deep analysis procedures to two sub-skills:

- **`ado-issue-analyzer`** — ADO ticket intake, artifact download, DB analysis, Grafana query procedures, squad tagging, ADO posting
- **`rosbag-rca`** — Deep rosbag investigation with 7 scripts, phase-based modular loading, source code tracing

When a phase says "delegate to sub-skill X", read that sub-skill's SKILL.md for the detailed procedures. **Do not guess from memory.**

## Invocation

```
Analyze ticket 95672                     # scout mode (MCP-only)
Analyze ticket 95672 --scan              # scan mode (scout + download artifacts)
Analyze ticket 95672 --full              # deep mode (scan + code checkout)
Analyze ticket 95672 --full --auto       # deep mode + posts to ADO without asking
```

### Escalation Modes

| Mode | Flag | Scope | When |
|------|------|-------|------|
| Scout (default) | _(none)_ | MCP-only: ADO + Grafana + Slack + GitHub | Default |
| Scan | `--scan` | Scout + download artifacts (rosbags, DB dumps) | Loki insufficient |
| Deep | `--full` | Scan + code repo checkout + file:line search | No code path found |

### Expected Duration

| Mode | Typical | Taking Too Long |
|------|---------|-----------------|
| Scout (single domain) | 10-15 min | >20 min → summarize, suggest scan mode |
| Scan (single domain) | 30-45 min | >60 min → check for hypothesis loop |
| Deep/cross-domain | 45-60 min | >90 min → cap and report partial findings |

---

## Pipeline Phases

```
┌─────────────────────────────────────────────────────────────┐
│  ADO INVESTIGATION                                          │
│                                                             │
│  Phase 1: Intake ──► Phase 2: Similarity ──► Phase 3: Time  │
│  [senior-support-lead]                                      │
│                                                             │
│  ══════════════ HALT GATE 1 ════════════════                │
│  No Slack until after Grafana logs are locked               │
│                                                             │
│  LOG INVESTIGATION                                          │
│                                                             │
│  Phase 4: Grafana + Artifacts (parallel)                    │
│  [log-system] + [log-rosbag?] + [log-db?]                   │
│                                                             │
│  Phase 5: Log Finalization → LOCK findings                  │
│  [senior-support-lead]                                      │
│                                                             │
│  ══════════════ HALT GATE 2 ════════════════                │
│  Locked findings: Slack can verify, never override          │
│                                                             │
│  SLACK + CODE                                               │
│                                                             │
│  Phase 6: Slack Verify  │  Phase 7: Code Trace              │
│  [slack-*] (parallel)   │  [github-*] (parallel)            │
│                                                             │
│  ══════════════ HALT GATE 3 ════════════════                │
│  ≥3 evidence categories before posting                      │
│                                                             │
│  SYNTHESIS + OUTPUT                                         │
│                                                             │
│  Phase 8: Hypothesis ──► Phase 9: Impact ──► Phase 10: RCA  │
│  [lead ↔ reviewer]      [pm-*]               [lead → ADO]   │
└─────────────────────────────────────────────────────────────┘
```

---

## Phase 1: Ticket Intake

**Agent:** `senior-support-lead`
**Procedures:** `ado-issue-analyzer/SKILL.md` — Preflight, MCP auth, ticket fetch

1. Fetch ADO work item with full expansion (relations, comments)
2. Extract structured metadata: title, description, timeline, robot number, site, area path, devices
3. Read comments for Slack links, Grafana URLs, PR references (context only, NOT findings)
4. Download text artifacts: `links.txt` → Grafana params; `versions.txt` → SW versions
5. Parse attachment URLs: distinguish `gaapiserver` shared URLs (downloadable via `rapyuta_download.py`) from `console.rapyuta.io/devices/<id>/uploads/<logId>` URLs (downloadable via `rapyuta_download.py --console-url`)
6. **Slack thread rosbag URL scan** — harvest download URLs from the auto-posted engineering support thread (URLs only — NO reading of analysis text or engineer opinions):
   1. Search Slack: `search_messages(query="<ticket_id> in:#sootballs_engineering_support")` to find the Azure Boards bot auto-post
   2. If thread found → `get_thread_replies(channel_id, thread_ts)` to read all replies
   3. Scan every reply for URLs matching: `https://console.rapyuta.io/devices/<device_id>/manage?...logId=fileupload-*`
   4. For each URL found, extract: `device_id`, `logId`, `org`, `project` from URL query params, and `filename` from link text
   5. **Validate relevance:** filename must contain the robot name from the ticket AND the time range in the filename must cover the incident timestamp (format: `YYYY_MM_DD_HH_MM_SS` start/end)
   6. Store validated URLs as `rosbag_links[]` in `ticket_packet.yaml`
   7. **⚠️ HALT GATE 1 PROTECTION:** Extract ONLY URLs from the thread. Do NOT read, store, or reason about any analysis text, engineer opinions, or diagnostic conclusions in the thread replies. This preserves independent log investigation in Phase 4.
   8. If no thread found or no matching URLs → `rosbag_links: []` (empty is fine — Phase 4 activates from ADO attachments OR rosbag_links)
   9. **⚠️ RETENTION WARNING:** Rapyuta console file uploads have limited retention. URLs discovered here may return 404 if the investigation is delayed. Phase 4 must attempt download immediately when rosbag_links[] is non-empty.
7. Classify domain: robot | backend | fleet | frontend | mixed

**Output:** `ticket_packet.yaml` → saved to `investigations/<ticket_id>/ticket/`

### ticket_packet.yaml — rosbag_links schema

```yaml
rosbag_links:
  - source: slack_engineering_support
    thread_ts: "1774856881.613789"
    url: "https://console.rapyuta.io/devices/92dd415e-.../manage?org=...&logId=fileupload-..."
    device_id: "92dd415e-cc8a-4321-be97-ee48995fa57e"
    log_id: "fileupload-d752cdj32upc73b6cco0"
    org_id: "org-gphdqpaoluvkxqehdnzrhjpb"
    project_id: "project-d32fc7qa26lc738voacg"
    filename: "amr05-alc-brk-001-2026_03_30_13_15_00-2026_03_30_14_00_00.tar.xz"
    robot_match: true          # filename contains ticket robot name
    time_coverage: true        # filename time range covers incident timestamp
    validated: true            # both checks passed
```

### Domain Classification

| Ticket mentions... | Domain | Primary log agent |
|---|---|---|
| Robot error (NAV_, LBC_, motor, slip, Alica, PGS) | robot | log-system + log-rosbag |
| WMS, OWM, GWM, task, inventory, order | backend | log-system + log-db |
| Edge server, deployment, docker, fleet, OOM | fleet | log-system |
| UI, dashboard, screen blackout | frontend | log-system |
| Multiple domains or unclear | mixed | all |

## Phase 2: Similarity Search

**Agent:** `senior-support-lead`

1. Extract 2-3 keywords from title + error pattern from description
2. Search ADO: `search_workitem('<keywords>')` in sootballs-rops
3. Check ticket relations for Duplicate/Related links
4. Record matches: ticket IDs, titles, states, resolutions, fix PRs

**QUARANTINE:** Results are stored but NOT used until Phase 8. They must not bias the independent log investigation.

**⚠️ REGISTRY IS REFERENCE ONLY — NEVER A SHORTCUT.** Even if the investigation registry has an identical-looking past ticket with a known root cause and fix PRs, you MUST still execute ALL 10 phases independently. The registry provides leads to investigate, not answers to adopt. Every past root cause must be re-verified against THIS ticket's telemetry, code state, and timeline. A matching pattern from the registry is a hypothesis to test, not a conclusion to copy.

**Output:** `similar_tickets.yaml` → saved to `investigations/<ticket_id>/similar_tickets/`

## Phase 3: Timeline Extraction

**Agent:** `senior-support-lead`

1. Compute incident time: `Custom.TimeofOccurrence` → UTC epoch
2. Compute investigation window: incident ± 10 min (± 30 min for slow-propagating issues)
3. Merge with Grafana params from `links.txt`

**Output:** `time_window.yaml` → saved to `investigations/<ticket_id>/timeline/`

---

### ═══ HALT GATE 1 ═══

**No Slack agents until Phase 5 completes.** Logs are ground truth. Slack contains engineer opinions and AI summaries that will bias investigation if read first.

---

## Phase 4: Grafana + Artifact Analysis

**Agents:** Dispatched by domain routing (parallel)
- `log-system` — ALWAYS dispatched (Grafana Loki + Tempo)
- `log-rosbag` — IF rosbags in ADO attachments OR `rosbag_links[]` in `ticket_packet.yaml` is non-empty. When activated via `rosbag_links[]`, download the files first using `rapyuta_download.py --console-url <url>` (see `scan_phases.md` — Rosbag Download from Console URLs). **⚠️ CRITICAL: Rapyuta console file uploads expire. Download IMMEDIATELY during Phase 4 — do NOT defer. If download returns 404, the files are permanently lost. Record the failure in `04_logs/rosbag/` and salvage any rosout data engineers may have posted in the Slack thread.**
- `log-db` — IF PostgreSQL dumps in artifact inventory

### log-system Workflow (6-step Loki + 4-step Tempo)

1. **Stats check** — verify data exists in window for each deployment
2. **Pattern discovery** — server-side template mining + 24h baseline comparison
3. **Spike detection** — time-bucketed counts using FULL Sootballs_LOG_REGEX
4. **Raw fetch** — targeted fetch around spikes (±2 min, limit=100)
5. **Duration chase** — jump backward protocol (up to 3 jumps)
6. **Reboot detection** — characterize log gaps, flag power loss
7. **Tempo attribute discovery** — `tempo_get-attribute-names`
8. **Tempo trace search** — TraceQL with Loki timestamps ± 2 min
9. **Tempo span aggregation** — count spans by service, operation, state
10. **Tempo full trace** — `tempo_get-trace` for matching IDs

**MANDATORY:** `site=` filter on edge01-edge04 (shared devices).

### Loki Query Notes (verified in 97251 + 97294 investigations)

- **`query_loki_logs` DOES honor `startRfc3339` / `endRfc3339` params.** Previous documentation claiming time range params are ignored was wrong. Use them for historical queries.
- **`site` vs `deployment_name` labels are DIFFERENT.** `site` = site code (e.g. `stlnwt001`), `deployment_name` = individual AMR/service name (e.g. `amr01`, `gbc`, `journald`). **Always query with `site=` first**, then narrow by `deployment_name` for specific robot/service. Do NOT assume `deployment_name` contains the site code.
- **Use `loki_discovery.py` to find correct labels.** Example: `python3 ado-issue-analyzer/references/loki_discovery.py --label site --uid yodxs7y4k --hours 240 | grep stl`
- **Robot logs in Loki vary by site.** Some sites forward all AMR logs to Loki via OTel. Always check with `loki_discovery.py` before assuming robot logs are absent.
- **GBC uses numeric robot IDs.** GBC logs refer to robots as "agent 21" or "robot 21", not "amr21". When searching GBC logs for a specific robot, use `|~ "21"` or `|~ "agent 21"`, not `|~ "amr21"`.
- **journald logs from AMRs.** System-level logs (kernel, sshd, spidermon) appear under `deployment_name="journald"` with `hostname="amr01"`. Use for USB/kernel/boot diagnostics.
- **Reboot detection via monotonic timestamps.** `_MONOTONIC_TIMESTAMP` in journald entries = time since boot. Compare with wall clock to calculate boot time.
- **Container restart detection.** Different `filename` values in container logs (the container ID hash) indicate the container was restarted — use to confirm power cycles.
- **Loki retention is ~30 days.** Incidents older than ~30 days will have zero entries. Always check data age before querying. If expired, pivot to ADO tickets + code trace as primary evidence.
- **htskob001 uses per-robot deployment_name.** `deployment_name="amr07"` for robot 7, NOT "gbc". All 65+ robots have individual deployment_name labels.
- **404 responses in GWM may not be logged as ERROR.** Map layer 404s (`GET /v1/map/0/layer/localization → 404`) appear in GWM logs but at INFO/WARN level — search with `|~ "404"` not `detected_level="error"`.
- **Error 2002 is state-based, never explicitly logged.** TASK_RECOVERY_LOCATION_VALIDATION_FAILURE is inferred from GBC behavior ("waiting for task recovery" loop), not from a direct error log line.

### Known Sootballs Sites

| Site | site label | deployment_name | Notes |
|------|-----------|----------------|-------|
| Ishida Shiga | isdsig001 | isdsig001 | 23 AMRs, robot logs forwarded to Loki via OTel |
| SBS Toshiba Niwatoko | stlnwt001 | amr01..N (per AMR) | Site label ≠ deployment_name. Use `{site="stlnwt001", deployment_name="amr01"}` |
| Kaoiwt (largest JP) | kaoiwt001 | — | 65 AMRs |
| Honda Logicom Kasugai | hlcksg001 | gbc, gwm, ims, auth | 20 AMRs, GBC uses "agent N" format |
| Makunika Yokohama | mncyok001 | amr01..N, gwm | Robot logs in Loki; AMCL open-space issue site |
| LOGISTEED Kobe | htskob001 | amr01..amr65, gbc | 65+ AMRs, ~30-day Loki retention, PGS null trace cluster site, PGS duplicate guide cluster site. PGS-specific queries: `\|~ "serviced without reservation"`, `\|~ "Messages not synced"` |
| SENKO Urawa PD Center | skourw001 | wlan-timeout-detector, gbc, auth, ims, gwm, journald | Per-service deployment names |

### log-rosbag Workflow (Conditional)

**Procedures:** `rosbag-rca/SKILL.md` + phase files in `rosbag-rca/phases/`

Scripts in `rosbag-rca/scripts/`: bag_inspect, rosout_extract, msg_inspect, frequency_check, timeline_extract, cross_correlate, state_transitions.

### log-db Workflow (Conditional)

**Procedures:** `ado-issue-analyzer/SKILL.md` DB Analysis section + `ado-issue-analyzer/references/db_guide.md`

Load dump via `load_db.py`, query gwm_core/wms/gbc/ims tables, use `search_db_dump.py` for quick text search.

**Output:** Per-agent findings → saved to `investigations/<ticket_id>/logs/{loki,tempo,rosbag,db}/`

## Phase 5: Log Finalization

**Agent:** `senior-support-lead`

1. Build unified timeline — merge Loki + Tempo + Rosbag + DB chronologically
2. Measure error volume — baseline (24h prior) vs incident window
3. Identify preliminary findings — ONLY from log/telemetry sources
4. **LOCK findings** — log-based findings are now immutable

**Output:** `locked_log_findings.yaml` → saved to `investigations/<ticket_id>/locked_findings/`

---

### ═══ HALT GATE 2 ═══

**Locked findings cannot be modified.** Slack can VERIFY or ADD — never OVERRIDE logs. If Slack contradicts logs → trust logs, flag the conflict.

---

## Phase 6: Slack Verification

**MANDATORY:** Read `issue-analyzer/references/slack_channels.yaml` FIRST. All Slack searches MUST use the `in:#channel-name` modifier — workspace-wide search is prohibited.

**Channel selection:**
1. Always search: all channels listed under `always:` (7 core channels)
2. Site match: if ticket's `site_id` matches a `site_channels` entry → add that channel
3. Result: typically 7-8 channels instead of 147

**Agents:** Dispatched by domain routing (parallel)
- robot → `slack-robot`
- backend → `slack-backend`
- fleet/frontend → `slack-ops`
- mixed → all three

**Safety rules:**
- Use `conversations.replies` ONLY — NEVER `conversations.history`
- URL parsing: `p<timestamp>` → insert `.` before last 6 digits
- NEVER search without `in:#channel-name` — see `slack_channels.yaml`

Each agent extracts: issue, cause, recovery, action taken, temporary solution, permanent solution.

**Convergence check** against locked log findings:
- **aligns** → increases confidence ("independently confirmed")
- **contradicts** → trust logs, flag the conflict explicitly
- **new_info** → label as "reported by operator, not verified in telemetry"

**Output:** `slack_summary.yaml` → saved to `investigations/<ticket_id>/slack/`

## Phase 7: Code Trace

**Agents:** Dispatched by domain routing (parallel)
- robot → `github-robot` (rr_sootballs, rr_localization, rr_io_amr)
- backend → `github-backend` (sootballs_wms_interface, sootballs_tasks, sootballs_ims, rr_gbc)
- frontend → `github-frontend` (rr_amr_ui, rr_sootballs_robot_ui)

**SW version binding:** Always check out the deployed tag, never main/latest.

**Scout-mode (default — MCP-only, no checkout):**
1. Search code path: `mcp_github_search_code` with error string / function name scoped to repo (e.g. `q="BLOCKED_GOAL repo:rapyuta-robotics/smac_planner"`)
2. Read source: `mcp_github_get_file_contents` to inspect the matching file at the deployed tag
3. Search fix PRs: GitHub search for PRs mentioning error/function/ticket
4. Verify fix deployment: compare PR merge commit with deployed tag

**Scan-mode (`--scan` — includes artifact download, no local checkout):**
1. Same as Scout-mode steps 1-4
2. Additionally: downloaded rosbag/DB artifacts are available for log-rosbag and log-db agents in Phase 4
3. Code trace still uses MCP (no local repo checkout)

**Deep-mode (`--full` — local checkout):**
1. Search code path: find file:line for error pattern from log findings
2. Search fix PRs: GitHub search for PRs mentioning error/function/ticket
3. Verify fix deployment: `git merge-base --is-ancestor <fix_hash> <deployed_tag>`

**Output:** `trace_chain.yaml` → saved to `investigations/<ticket_id>/code_trace/`

---

### ═══ HALT GATE 3 ═══

**≥3 evidence categories required before posting.** Categories: Grafana, Code, Artifact, Git, Slack. If <3 → escalate mode (scout → scan → deep).

---

## Phase 8: Hypothesis Formulation + Adversarial Review

**Agents:** `senior-support-lead` (formulate) ↔ `senior-support-review` (challenge)
**Max loops:** 2

### Formulation (senior-support-lead)

1. **Unquarantine** Phase 2 similar tickets — NOW merge them as HYPOTHESES TO TEST, not as confirmed answers. Even if a registry entry has the exact same error + site + component, treat it as "this is what happened last time — does the evidence from THIS investigation independently support the same conclusion?"
2. **Build convergence checklist** — see `agents/references/convergence_checklist.md`

```
Source          │ Finding              │ Converges?
────────────────┼──────────────────────┼──────────
Loki logs       │ [error + volume]     │ ✓/✗/N/A
Tempo traces    │ [state + spans]      │ ✓/✗/N/A
Rosbag/DB       │ [onboard data]       │ ✓/✗/N/A
Code analysis   │ [file:line path]     │ ✓/✗/N/A
Slack engineers │ [diagnosis]          │ ✓/✗/N/A
Similar tickets │ [match confidence]   │ ✓/✗/N/A
```

3. **Build causal chain** — Step → What → Evidence Source
4. **Formulate hypothesis** — root cause + contributing factors
5. **Determine confidence** — ≥3 sources converge → HIGH, else MEDIUM/LOW

### Challenge (senior-support-review)

1. Check confirmation bias — does evidence actually support or just look like it?
2. Check hallucination — every claim must have a cited log/code/trace reference
3. Check alternative causes — what else could explain the same symptoms?
4. Check causal direction — is A→B proven, or just co-occurred?
5. Verdict: ACCEPT / REVISE (with specific objections)

**If LOW confidence after 2 loops** → escalate mode before posting.

**Output:** `hypothesis.yaml` + `convergence_checklist.md` → saved to `investigations/<ticket_id>/hypothesis/`

## Phase 9: Impact Assessment

**Agents:** Domain-relevant PMs dispatched in parallel, merged by `senior-support-lead`
- robot → `pm-robot`
- backend → `pm-wms`
- fleet/frontend → `pm-fleet`

**Scoring:** Severity × Reach × Frequency → P1-P4

| Priority | SLA |
|----------|-----|
| P1 | 4 hours |
| P2 | 1 business day |
| P3 | 3 business days |
| P4 | Next sprint |

**Output:** `impact_assessment.yaml` → saved to `investigations/<ticket_id>/impact/`

## Phase 10: Resolution — Report + Post + Close

**Agents:** `senior-support-lead` (report) + `senior-support-review` (closure verification)

### Report Generation

1. Write RCA report using `agents/references/comment_template.md`
2. Sections: problem summary, findings (key events), root cause (causal chain), affected component, error volume, related tickets, fix status, recommended squad

### Post to ADO

- **Interactive mode (default):** Show findings, ask "Shall I post this analysis to ADO and tag {squad}?"
- **Autonomous mode (`--auto`):** Post immediately

3. Post comment: `wit_add_work_item_comment` (HTML format)
4. Tag squad: update `Custom.IdentifiedSquad` using `ado-issue-analyzer/references/squad_registry.md`

### Closure Verification (senior-support-review)

1. Verify ADO comment on correct ticket
2. Verify evidence chain: every claim has log/code/DB reference
3. Verify squad tag: correct squad assigned
4. Verify no hallucination: no made-up log lines or timestamps
5. ACCEPT → done | REJECT → loop back to Phase 4

**Output:** `RCA-<TICKET>-<SITE>-<COMPONENT>.md` + `RCA-<TICKET>-ado_comment.html` → saved to `investigations/<ticket_id>/10_rca_report/`

### Post-Investigation Update (MANDATORY)

After every completed investigation, update the knowledge base:

1. **Investigation registry** — append entry to `issue-analyzer/references/investigation_registry.md` with ticket ID, site, error, root cause, key Loki queries that worked
2. **Known Sites table** — add site if new (in this SKILL.md)
3. **Loki Query Notes** — add any new label discovery or query pattern learned
4. **Similar tickets pattern** — if a recurring pattern is found, note it in the registry for future cross-reference

This ensures each investigation makes the next one faster.

---

## Hard Rules

1. **Grafana before Slack** — independent telemetry first (Halt Gate 1)
2. **Site filter on edge** — ALWAYS `site=` on edge01-04
3. **Full LOG_REGEX** — never a subset for spike detection
4. **Evidence before posting** — ≥3 categories or escalate (Halt Gate 3)
5. **Human comments = context** — never findings
6. **conversations.replies only** — never conversations.history
7. **SW version binding** — deployed tag, never main
8. **Verify fix via PR** — never claim "fix deployed" from version alone
9. **Registry = reference, not answer** — NEVER skip phases or adopt a past root cause without independent verification from THIS ticket's evidence. The investigation registry and similar tickets are leads to investigate, not conclusions to copy. Always run all 10 phases.

## Quality Rubrics

Path-adapted rubrics live in `issue-analyzer/references/rca_template.md` (§10). Quick summary:

| Path | Min Steps | Fishbone Adaptation |
|------|-----------|---------------------|
| Robot | ≥10 | Software / Controller / Detector / Sensors / Physics |
| DB | ≥5 | Data / API / Backend / Config / External |
| UI | ≥5 | Frontend / API / Data / Cache / Config |
| Fleet | ≥7 | Fleet / Edge / Robot / Server / Config |

## Evidence Tagging

Tag every finding with the hypothesis it affects:
- **[Ha]**, **[Hb]** — supports this hypothesis
- **[!Hb]** — contradicts / eliminates this hypothesis
- **[neutral]** — relevant context, doesn't favor any hypothesis

Classify evidence strength:
- **Diagnostic** — strongly favors one hypothesis, unlikely under alternatives
- **Consistent** — compatible but also others
- **Contradictory** — directly inconsistent
- **Absent** — expected evidence that's missing (informative)

## Investigation Storage

Each investigation creates a folder at `investigations/<ticket_id>/` with phase outputs saved per the pipeline storage config. Run `investigations/new_investigation.sh <ticket_id>` to scaffold.

## Error Recovery

**Stop and ask on failure. Never improvise.**

| Error | Action |
|---|---|
| MCP auth fails (ADO/Slack/Grafana) | Stop. Report which failed, how to fix. |
| No artifacts match domain | Report gap. Suggest mode escalation or domain switch. |
| Hypothesis loop (2 cycles, no support) | Stop iterating. Report what IS known + specific gaps. |
| Download/script fails | Stop. Report the error. |

## Reference Files

| File | Location | When to read |
|------|----------|-------------|
| Pipeline config | `agents/pipeline.yaml` | Start of investigation |
| Handoff schemas | `agents/references/handoff_schemas.yaml` | When building phase outputs |
| Convergence checklist | `agents/references/convergence_checklist.md` | Phase 8 |
| Comment template | `agents/references/comment_template.md` | Phase 10 |
| RCA template + rubrics | `issue-analyzer/references/rca_template.md` | Phase 8/10 |
| Squad registry | `ado-issue-analyzer/references/squad_registry.md` | Phase 10 |
| DB guide | `ado-issue-analyzer/references/db_guide.md` | Phase 4 (log-db) |
| Rosbag guide | `ado-issue-analyzer/references/rosbag_guide.md` | Phase 4 (log-rosbag) |
| Hypothesis framework | `rosbag-rca/references/hypothesis_framework.md` | Phase 8 |
| Investigation registry | `issue-analyzer/references/investigation_registry.md` | Phase 2 (similarity), Phase 8 (unquarantine), post-investigation |

## Decision Matrix

| Condition | Action |
|---|---|
| MCP auth fails | Stop. Tell user what failed. |
| Slack says "not an issue" + verified in logs | Short-circuit → Phase 10 with verification evidence |
| Robot error in ticket | Domain = robot. log-system + log-rosbag dispatched. |
| WMS/OWM/GWM keywords | Domain = backend. log-system + log-db dispatched. |
| Edge/deployment/fleet | Domain = fleet. log-system only. |
| UI/frontend | Domain = frontend. log-system only. |
| Ambiguous | Domain = mixed. All agents dispatched. |
| Scout mode insufficient | Escalate to scan (download artifacts). |
| Scan mode insufficient | Escalate to deep (code checkout). |
| Triage inconclusive after 2 loops | Post partial findings with [INCONCLUSIVE] tag + gaps listed. |
