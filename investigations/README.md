# Investigations Archive

Each subfolder is one complete investigation, named by ADO ticket number.

## Folder Naming

```
investigations/
├── 96803/              ← ADO ticket #96803
├── 97442/              ← ADO ticket #97442
├── 97880/
└── ...
```

## Structure Per Investigation

Every investigation folder follows this layout. Folders are prefixed with their
pipeline phase number (`01_`–`10_`) so they sort in execution order.

```
<ticket_id>/
│
├── README.md                        ← Investigation summary (auto-generated)
│
├── 01_ticket/                       ← Phase 1: ADO ticket data
│   ├── ticket_packet.yaml           ← Structured intake metadata
│   ├── work_item.json               ← Raw ADO work item response
│   ├── comments.json                ← ADO comments (context, not findings)
│   └── relations.json               ← Linked tickets, PRs, parent bugs
│
├── 01_artifacts/                    ← Phase 1: Downloaded attachments
│   ├── links.txt                    ← Grafana URLs from ticket
│   ├── versions.txt                 ← SW versions per component
│   └── *.txt                        ← Other text attachments
│
├── 02_similar_tickets/              ← Phase 2: Quarantined matches
│   └── similar_tickets.yaml         ← Matching ADO tickets (quarantined until Phase 8)
│
├── 03_timeline/                     ← Phase 3: Time window
│   └── time_window.yaml             ← Incident time ± 10/30 min, Loki params
│
├── 04_logs/                         ← Phase 4: Log investigation data
│   ├── loki/                        ← Grafana Loki query results
│   │   ├── stats.json               ← Step 1: Data existence check
│   │   ├── patterns.json            ← Step 2: Pattern discovery
│   │   ├── spikes.json              ← Step 3: Spike detection
│   │   ├── raw_*.json               ← Step 4: Targeted raw fetch
│   │   └── reboot.json              ← Step 6: Reboot detection
│   ├── tempo/                       ← Grafana Tempo trace results
│   │   ├── traces.json              ← TraceQL search results
│   │   └── spans.json               ← Span aggregation
│   ├── rosbag/                      ← Rosbag analysis (if bags available)
│   │   ├── *.bag                    ← Raw bag files (or symlinks)
│   │   ├── bag_inspect.txt          ← Topic inventory
│   │   ├── rosout_errors.txt        ← Extracted errors
│   │   ├── frequency.txt            ← Publish frequency analysis
│   │   ├── state_transitions.txt
│   │   └── cross_correlations.txt
│   └── db/                          ← Database analysis (if dumps available)
│       ├── *.sql                    ← Raw dump files (or symlinks)
│       ├── task_traces.json         ← Task state traces
│       └── anomalies.json           ← Data anomalies, constraint violations
│
├── 05_locked_findings/              ← Phase 5: LOCKED log findings
│   ├── locked_log_findings.yaml     ← Immutable after Phase 5
│   ├── unified_timeline.md          ← Chronological event timeline
│   └── error_volume.md              ← Baseline vs incident comparison
│
├── 06_slack/                        ← Phase 6: Slack thread analysis
│   ├── threads/                     ← Raw thread data per URL
│   │   └── <channel>_<ts>.json
│   └── slack_summary.yaml           ← Structured summary with convergence check
│
├── 07_code_trace/                   ← Phase 7: Source code analysis
│   ├── trace_chain.yaml             ← file:line trace from symptom to root cause
│   └── fix_pr_status.yaml           ← PR search results, deployment verification
│
├── 08_hypothesis/                   ← Phase 8: Synthesis
│   ├── hypothesis.yaml              ← Root cause, contributing factors, confidence
│   ├── convergence_checklist.md     ← Filled convergence checklist
│   ├── causal_chain.md              ← Step-by-step causal chain
│   └── review_log.md               ← Adversarial reviewer challenges + responses
│
├── 09_impact/                       ← Phase 9: Impact assessment
│   └── impact_assessment.yaml       ← Priority, SLA, squad, customer impact
│
└── 10_rca_report/                   ← Phase 10: Final output
    ├── rca_report.md                ← Markdown version of the RCA
    ├── rca_comment.html             ← HTML posted to ADO
    └── closure_verification.md      ← Reviewer's closure checklist
```

## The 10-Phase Investigation Pipeline

The investigation system uses a **15-agent pipeline** with **3 halt gates** that enforce evidence integrity. Each phase builds on the previous, and certain phases cannot begin until a gate condition is met. The pipeline is designed to prevent confirmation bias — logs are always analyzed before human opinions (Slack) are read.

```
ADO INTAKE ─────────────────── LOG INVESTIGATION ──────────────── SYNTHESIS & OUTPUT
                                                                  
Phase 1 → Phase 2 → Phase 3 ═══ GATE 1 ═══ Phase 4 → Phase 5 ═══ GATE 2 ═══ Phase 6 ─┐
                                                                              Phase 7 ─┤
                                                                                       ↓
                                                           Phase 8 ═══ GATE 3 ═══ Phase 9 → Phase 10
```

### Phase 1: Ticket Intake

**Agent:** `senior-support-lead`

Fetches the ADO work item with full expansion (relations, comments, attachments). Extracts structured metadata — title, description, incident timeline, robot number, site code, SW version, area path. Downloads text attachments (`links.txt` for Grafana URLs, `versions.txt` for SW versions). Classifies the domain (robot / backend / fleet / frontend / mixed) to determine which specialist agents to dispatch later.

**Output:** `01_ticket/ticket_packet.yaml` — the structured intake that all subsequent phases reference.

### Phase 2: Similarity Search

**Agent:** `senior-support-lead`

Searches ADO for tickets with matching keywords, error patterns, and site/robot combinations. Checks ticket relations for Duplicate/Related links. Records matches with titles, states, resolutions, and fix PRs.

**QUARANTINE rule:** Results are stored but deliberately **not used** until Phase 8. This prevents past investigations from biasing the independent log analysis. Even an identical-looking ticket with a known root cause is treated as a hypothesis to test, not an answer to adopt.

**Output:** `02_similar_tickets/similar_tickets.yaml` — quarantined until Phase 8 unquarantine.

### Phase 3: Timeline Extraction

**Agent:** `senior-support-lead`

Computes the investigation time window from `Custom.TimeofOccurrence` or ticket timestamps. Typical window: incident ± 10 minutes (± 30 minutes for slow-propagating issues like fleet-wide degradation). Merges with Grafana parameters extracted from `links.txt` in Phase 1.

**Output:** `03_timeline/time_window.yaml` — defines the exact UTC window for all log queries.

---

### ═══ HALT GATE 1 ═══

> **No Slack agents may run until Phase 5 completes.** Logs are ground truth. Slack threads contain engineer opinions and AI-generated summaries that will bias investigation if read before independent log analysis is locked.

---

### Phase 4: Grafana + Artifact Analysis

**Agents:** Dispatched in parallel by domain routing:
- `log-system` — **always** dispatched (Grafana Loki + Tempo)
- `log-rosbag` — if rosbag files are in the artifact inventory
- `log-db` — if PostgreSQL dumps are available

The `log-system` agent runs a 6-step Loki workflow and 4-step Tempo workflow:

| Step | Loki Workflow | Purpose |
|------|--------------|---------|
| 1 | Stats check | Verify data exists in the time window for each deployment |
| 2 | Pattern discovery | Server-side template mining + 24h baseline comparison |
| 3 | Spike detection | Time-bucketed counts using the full Sootballs LOG_REGEX |
| 4 | Raw fetch | Targeted fetch around spikes (± 2 min, limit=100) |
| 5 | Duration chase | Jump backward protocol (up to 3 jumps) for root-cause timing |
| 6 | Reboot detection | Characterize log gaps, flag power loss events |

| Step | Tempo Workflow | Purpose |
|------|---------------|---------|
| 7 | Attribute discovery | `tempo_get-attribute-names` for available trace dimensions |
| 8 | Trace search | TraceQL queries with Loki timestamps ± 2 min |
| 9 | Span aggregation | Count spans by service, operation, state |
| 10 | Full trace | `tempo_get-trace` for matching trace IDs |

If rosbags are available, `log-rosbag` runs seven analysis scripts: `bag_inspect` (topic inventory), `rosout_extract` (error extraction), `msg_inspect` (message structure), `frequency_check` (publish rate analysis), `timeline_extract` (chronological reconstruction), `cross_correlate` (inter-topic timing), `state_transitions` (state machine replay).

**Key constraint:** Loki retention is ~30 days. Incidents older than this have zero log entries — the pipeline pivots to ADO tickets + code trace as primary evidence.

**Output:** `04_logs/{loki,tempo,rosbag,db}/` — raw query results and structured findings.

### Phase 5: Log Finalization

**Agent:** `senior-support-lead`

Builds a unified timeline by merging Loki + Tempo + Rosbag + DB findings chronologically. Measures error volume (baseline 24h prior vs incident window). Identifies preliminary findings from **log/telemetry sources only** — no human opinions at this stage.

**LOCK operation:** Log-based findings become **immutable** after this phase. No subsequent phase can modify them. Slack can verify or add new information, but never override what the logs show.

**Output:** `05_locked_findings/locked_log_findings.yaml` — the immutable evidence foundation.

---

### ═══ HALT GATE 2 ═══

> **Locked findings cannot be modified.** Slack agents (Phase 6) can **verify** or **add** information, but never **override** log-based findings. If Slack contradicts logs, trust the logs and flag the conflict explicitly.

---

### Phase 6: Slack Verification

**Agents:** Dispatched in parallel by domain routing:
- robot → `slack-robot`
- backend → `slack-backend`
- fleet/frontend → `slack-ops`
- mixed → all three

Each agent extracts from Slack threads: issue description, suspected cause, recovery steps taken, temporary solution, permanent solution. Findings are classified against locked log findings:

| Classification | Meaning |
|---------------|---------|
| **aligns** | Independently confirms a locked finding → increases confidence |
| **contradicts** | Conflicts with logs → trust logs, flag the conflict |
| **new_info** | Not seen in logs → label as "reported by operator, not verified in telemetry" |

**Safety rules:** Only `conversations.replies` is used (never `conversations.history`). Slack URL timestamps are parsed by inserting `.` before the last 6 digits.

**Output:** `06_slack/slack_summary.yaml` — structured summary with convergence classification.

### Phase 7: Code Trace

**Agents:** Dispatched in parallel by domain routing:
- robot → `github-robot` (rr_sootballs, rr_localization, rr_io_amr)
- backend → `github-backend` (sootballs_wms_interface, sootballs_tasks, rr_gbc)
- frontend → `github-frontend` (rr_amr_ui, rr_sootballs_robot_ui)

Traces the error path from symptom to source code. The depth depends on investigation mode:

| Mode | Code Trace Approach |
|------|-------------------|
| **Scout** | MCP-only: `mcp_github_search_code` + `mcp_github_get_file_contents` at deployed tag |
| **Scan** | Same as Scout (code trace uses MCP, artifacts available for log agents) |
| **Deep** (`--full`) | Local checkout at deployed tag: `grep -rn`, file:line reading, `git log`, `git blame` |

All modes verify fix PRs against the deployed SW version to confirm whether known fixes were actually running at incident time.

**Output:** `07_code_trace/trace_chain.yaml` — file:line trace from symptom to root cause, plus fix PR deployment status.

---

### ═══ HALT GATE 3 ═══

> **≥ 3 evidence categories required before posting.** Categories: Grafana, Code, Artifact, Git, Slack. If fewer than 3 categories have findings, escalate the investigation mode (scout → scan → deep) before proceeding.

---

### Phase 8: Hypothesis Formulation + Adversarial Review

**Agents:** `senior-support-lead` (formulate) ↔ `senior-support-review` (challenge)
**Max loops:** 2

The lead agent **unquarantines** Phase 2 similar tickets and merges them as hypotheses to test — not as confirmed answers. Builds a convergence checklist mapping every evidence source to the hypothesis it supports or contradicts:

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

The **adversarial reviewer** then challenges the hypothesis: checks for confirmation bias, verifies every claim has a cited reference, proposes alternative causes, and checks causal direction ("did A cause B, or did they just co-occur?"). Verdict: ACCEPT or REVISE with specific objections. If confidence remains LOW after 2 loops, the investigation mode is escalated.

**Output:** `08_hypothesis/hypothesis.yaml` + `convergence_checklist.md` + `review_log.md`

### Phase 9: Impact Assessment

**Agents:** Domain-relevant PMs dispatched in parallel:
- robot → `pm-robot`
- backend → `pm-wms`
- fleet/frontend → `pm-fleet`

Scores the issue on three dimensions — **Severity** (how bad), **Reach** (how many affected), **Frequency** (how often) — to assign a priority:

| Priority | SLA Target | Typical Scope |
|----------|-----------|---------------|
| P1 | 4 hours | Site-down, safety, data loss |
| P2 | 1 business day | Major feature broken, workaround exists |
| P3 | 3 business days | Minor degradation, single robot |
| P4 | Next sprint | Cosmetic, edge case |

**Output:** `09_impact/impact_assessment.yaml`

### Phase 10: Resolution — Report + Post + Close

**Agents:** `senior-support-lead` (report) + `senior-support-review` (closure verification)

Generates the final RCA report (Markdown + HTML), posts an analysis comment to the ADO ticket, and tags the responsible squad. In interactive mode (default), the agent shows findings and asks for confirmation before posting. In `--auto` mode, it posts immediately.

The **closure verifier** checks: correct ticket, every claim has a log/code/DB reference, correct squad assignment, no hallucinated log lines or timestamps. ACCEPT → done. REJECT → loop back.

After every completed investigation, a **mandatory post-investigation update** adds entries to:
1. Investigation registry (quick lookup table + full investigation section)
2. Recurring error patterns (new or updated)
3. Known sites table and Loki query notes (if new discoveries)

**Output:** `10_rca_report/rca_report.md` + `rca_comment.html` + `closure_verification.md`

---

## File Conventions

| Convention | Rule |
|-----------|------|
| **Naming** | Folder = ADO ticket number (e.g., `96803/`) |
| **Large binaries** | Symlink rosbags/dumps instead of copying: `ln -s /path/to/original.bag rosbag/` |
| **YAML outputs** | All inter-phase artifacts use YAML for machine readability |
| **Markdown outputs** | Human-readable summaries and reports use Markdown |
| **JSON** | Raw MCP tool responses stored as JSON |
| **Immutability** | Files in `locked_findings/` must NOT be modified after Phase 5 |

## README.md Template (per investigation)

Each investigation's `README.md` is auto-generated with:

```markdown
# Investigation #{ticket_id} — {title}

| Field | Value |
|-------|-------|
| **Ticket** | #{ticket_id} |
| **Site** | {site_name} ({site_code}) |
| **Robot** | {robot_number} |
| **Domain** | {domain_classification} |
| **Time** | {timeline_utc} |
| **Priority** | {priority} (SLA: {sla_deadline}) |
| **Squad** | {squad_name} |
| **Confidence** | {confidence_level} ({convergence_score}) |
| **Status** | {investigation_status} |
| **Date** | {investigation_date} |

## Root Cause

{root_cause_summary}

## Evidence Sources Used

- [ ] Loki logs
- [ ] Tempo traces
- [ ] Rosbag data
- [ ] DB analysis
- [ ] Code trace
- [ ] Slack threads
- [ ] Similar tickets

## Quick Links

- ADO: {ado_url}
- Grafana: {grafana_url}
- Fix PR: {fix_pr_url}
```

## Usage

### Creating a new investigation folder

```bash
# From the workspace root
mkdir -p investigations/<ticket_id>/{ticket,artifacts,similar_tickets,timeline,logs/{loki,tempo,rosbag,db},locked_findings,slack/threads,code_trace,hypothesis,impact,rca_report}
```

### During pipeline execution

The `senior-support-lead` agent saves outputs to `investigations/<ticket_id>/` at each phase:
- Phase 1 → `ticket/ticket_packet.yaml` + `artifacts/`
- Phase 2 → `similar_tickets/similar_tickets.yaml`
- Phase 3 → `timeline/time_window.yaml`
- Phase 4 → `logs/loki/`, `logs/tempo/`, `logs/rosbag/`, `logs/db/`
- Phase 5 → `locked_findings/`
- Phase 6 → `slack/`
- Phase 7 → `code_trace/`
- Phase 8 → `hypothesis/`
- Phase 9 → `impact/`
- Phase 10 → `rca_report/`

### Referencing past investigations

Past investigations serve as reference for Phase 2 (similarity search) and Phase 8 (hypothesis). The `senior-support-lead` can read prior `hypothesis.yaml` and `rca_report.md` to identify recurring patterns.
