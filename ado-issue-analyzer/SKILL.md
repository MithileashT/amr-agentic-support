---
name: ado-issue-analyzer
description: "Analyze Azure DevOps tickets end-to-end — fetch work item, read linked Slack threads, download artifacts, analyze logs/bags/DB/traces, synthesize findings, and tag the responsible squad. Use this skill whenever the user mentions an ADO ticket number (e.g., 'analyze 96803', 'triage ticket 96446', 'look at ADO 95692'), asks to investigate a production issue or robot error, wants root cause analysis of OKS warehouse robot incidents, or says 'what caused this bug/issue'. Triggers on: ticket numbers, 'triage', 'root cause', 'investigate', 'analyze issue', ADO URLs, or references to OKS robot errors (NAV_, LBC_, BEC, sensorbar, motor, lifter), or Sootballs/AMR issues (sootballs, rr_io_amr, gbc, amr, IO-AMR, sootballs-rops, robot not moving, task not assigned, inventory error, missing columns in SUI)."
---

# ADO Issue Analyzer

Analyze Rapyuta Robotics OKS Azure DevOps tickets. Progressive depth: scout (MCP-only) → scan (download + local analysis) → deep (+ code search). Downloads and tools are acquired at the mode boundary, not frontloaded.

## ⛔ MANDATORY: Pipeline Orchestrator + RCA Template Chain

**This skill is a PROCEDURES reference. It does NOT contain the report template or section requirements.**

Before starting any investigation, you MUST read these workspace files in order:

| Step | File to read | What it provides | When |
|------|-------------|-----------------|------|
| 1 | `issue-analyzer/SKILL.md` | 10-phase pipeline, halt gates, domain routing, phase outputs | **Start of investigation** |
| 2 | `issue-analyzer/references/rca_template.md` | 12 required sections, YAML frontmatter, file naming convention, path-specific rubrics | **Phase 10 (before writing report)** |
| 3 | `rosbag-rca/phases/step9_report.md` | Extended report sections (Temporal Divergence, Defense-in-Depth template) — use for rosbag-based investigations | **Phase 10 (if rosbag data used)** |

### Report File Naming (quick-reference from rca_template.md)

```
RCA-<TICKET>-<SITE_CODE>-<ROBOT_OR_COMPONENT>.md
```

- Hyphens between tokens, underscores within tokens
- Lowercase everything except `RCA` prefix
- Examples: `RCA-97251-isdsig001-amr21.md`, `RCA-96902-skourw001-fleet.md`
- **NEVER** use generic names like `rca_report.md`

### Required Report Sections (quick-reference)

Every RCA report MUST include these 12 numbered sections in order:

1. Incident Summary (table)
2. Hypotheses (ICE scores)
3. Evidence (per-source subsections with [Ha]/[Hb] tags)
4. Causal Chain (≥7 steps with code locations)
5. Five Whys (table)
6. Fishbone Diagram (ASCII, path-adapted branches)
7. Hypothesis Resolution (verdict + evidence per hypothesis)
8. Recommendations (Defense-in-Depth layers L1-L4)
9. Evidence Gaps (table)
10. RCA Quality Rubric (4 criteria with citations)
11. Data Sources (table)
12. Pattern Match (if applicable)

**If you generate a report without reading `rca_template.md` first, the report WILL be structurally wrong.** This has been verified — see investigation 97635 where the template was skipped and 7 sections were missing.

### Phase Output File Naming

All phase outputs use numbered folder prefixes matching the pipeline:

```
investigations/<ticket_id>/
  01_ticket/ticket_packet.yaml
  02_similar_tickets/similar_tickets.yaml
  03_timeline/time_window.yaml
  04_logs/{loki,tempo,rosbag,db}/
  05_locked_findings/locked_findings.yaml
  06_slack/slack_summary.yaml
  07_code_trace/phase7_code_trace.yaml
  08_hypothesis/phase8_hypothesis.yaml
  09_impact/phase9_impact.yaml
  10_rca_report/RCA-<TICKET>-<SITE>-<COMPONENT>.md
```

**NEVER** use un-prefixed folder names like `ticket/`, `logs/`, `hypothesis/`.

## Modes

Three progressive depth levels. Each includes everything from the previous level.

| Mode | What it does | What it needs | When to use |
|---|---|---|---|
| **Scout** (default) | Read ticket → Loki logs → Tempo traces → synthesize + tag | ADO MCP + Grafana MCP only. **No downloads.** | Fast triage & routing. Covers most tickets. |
| **Scan** (`--scan`) | Scout + download artifacts → rosbags → DB dumps → site config | + Rapyuta token, `rosbags` lib, Docker (for DB) | Scout inconclusive, or data-heavy issues (WMS/OWM/GWM) |
| **Deep** (`--deep`) | Scan + align code repos → code search → root cause with file:line | + OKS repos checkout | Scan inconclusive, or need fix recommendation |

**`--auto`** is an orthogonal flag: posts comments + tags squads without asking for confirmation. Default is interactive (ask before posting).

**Escalation**: If a mode is inconclusive, the skill suggests escalating to the next level. Always asks before escalating — `--auto` only controls posting, not mode escalation.

## Product Detection (run before any phase)

**MCP server selection by product:**
- OKS → use `grafana-oks` MCP server for all Loki/Tempo calls
- Sootballs/AMR → use `grafana-amr` MCP server for all Loki calls
**Grafana AMR limitations:**
- investigations plugin NOT available — skip any `grafana-investigations` API calls
- Use `query_loki_logs` and `tempo_traceql-search` MCP tools directly
- If tool returns 404 Plugin not found → switch immediately to direct Loki query, do not retry investigations API
  Note: `grafana-amr` Tempo = Elasticsearch backend — include deep link in comment,
  do NOT call `tempo_traceql-search` via `grafana-amr`

Always prefix tool calls with the correct server:
- `grafana-oks__query_loki_logs` vs `grafana-amr__query_loki_logs`
- `grafana-oks__tempo_traceql-search` (OKS only — no AMR equivalent)

Detect the active product from the ticket URL or ADO project name.

| Ticket URL / ADO project contains | Product | Action |
|---|---|---|
| `rapyuta-robotics/Oks` | **OKS** | Use this file's defaults throughout |
| `sootballs-rops`, `sootballs`, `IO-AMR`, `AMR` | **Sootballs/AMR** | Read `references/sootballs_profile.md` and use its values for all product-specific fields |

**OKS is the default.** Only switch to Sootballs profile if the project name explicitly matches.

When Sootballs profile is active, substitute throughout all phases:
- Log regex: use `AMR_LOG_REGEX` instead of `OKS_LOG_REGEX`
- Grafana URL + environment: use Sootballs values from profile
- `$OKS_REF` → `$SOOTBALLS_REF`  |  `rr_oks_deploy` → `sootballs_sites`
- Component deployment names: use profile Component Scoping table
- Site resolution: follow profile Site Resolution section (ask user if not found in ticket)

## Invocation

- `Analyze ADO ticket 93316` → scout + interactive
- `Analyze ADO ticket 93316 --auto` → scout + autonomous (auto-escalates if inconclusive)
- `Analyze ADO ticket 93316 --scan` → scan + interactive
- `Analyze ADO ticket 93316 --deep` → deep + interactive
- `Analyze ADO ticket 93316 --deep --auto` → deep + autonomous

## Prerequisites (by mode)

**Scout** (always required):

| What | Where | How to get |
|---|---|---|
| ADO MCP | azure-devops-mcp | PAT in `~/.ado_pat` or `ADO_PAT` env |
| Grafana MCP | mcp-grafana | `GRAFANA_URL` + `GRAFANA_SERVICE_ACCOUNT_TOKEN` |

**Scan/Deep** prerequisites are in their reference files (`scan_phases.md`, `deep_phases.md`) — checked only when entering those modes.

**Optional** (any mode): Slack MCP — low-priority supplement, never blocks. **MUST be queried AFTER Loki/Tempo, never before.** Slack contains other AI analyses (GPT bot) that will bias investigation if read first.

## Reference Files

Helper scripts (`ado_download.py`, `load_db.py`, etc.) are in `references/` — see README.md for the full listing. Phase instructions reference them directly when needed.

Detailed lookup tables live in `references/` to avoid loading everything into context. **Read these only when the phase needs them:**

- `references/squad_registry.md` — Squad table, selection rules, component-to-squad mapping (Phase 7)
- `references/grafana_guide.md` — Loki LogQL patterns, Tempo TraceQL patterns, hostname mapping, disambiguation, environment UUIDs (Phase 3, 4)
- `references/db_guide.md` — Database/table guide, example queries, anomaly patterns (Scan Phase 1)
- `references/rosbag_guide.md` — Topic tables, Python template, analysis workflow (Scan Phase 2)
- `references/config_guide.md` — Deployment config structure, values.source.yaml sections, lookup patterns (Scan Phase 3)
- `references/comment_template.md` — HTML comment template, Grafana deep link construction, section guidelines (Phase 6)
- `references/scan_phases.md` — Scan entry (artifact download), DB analysis (Scan Phase 1), rosbag analysis (Scan Phase 2), site config (Scan Phase 3)
- `references/deep_phases.md` — Deep entry, repo version alignment (Deep Phase 1), code search (Deep Phase 2), existing fix search (Deep Phase 3)

**HARD RULE: Use reference scripts, never inline Python heredocs.**
- ADO data → `python3 references/ado_download.py <id>`
- Slack thread → `python3 references/slack_thread_fetcher.py --url <url>`
- Never write ad-hoc `python3 - <<'PY'` blocks — they bypass error handling,
  token resolution, and output structure that the reference scripts provide.
- If a reference script doesn't cover the needed operation → STOP and report
  what's missing rather than improvising inline code.

**HARD RULE: All downloaded/fetched data goes to `attachments/<id>/`.**

Every artifact the agent fetches MUST be saved locally before analysis:

| Source | Save command | Output path |
|---|---|---|
| ADO attachments | `python3 references/ado_download.py <id> --out attachments/<id>` | `attachments/<id>/` |
| Slack thread | `python3 references/slack_thread_fetcher.py --url <url> --out attachments/<id>/slack_thread.txt` | `attachments/<id>/slack_thread.txt` |
| Loki logs | Write raw JSON response to file before parsing | `attachments/<id>/loki_<deployment>_<timestamp>.json` |
| Tempo traces | Write raw trace JSON before parsing | `attachments/<id>/tempo_<service>_<timestamp>.json` |
| DB dump | Downloaded via rapyuta_download.py | `attachments/<id>/downloads/` |
| Rosbags | Downloaded via rapyuta_download.py | `attachments/<id>/downloads/` |

**Why:** VS Code Copilot stores MCP results in a session-scoped temp folder
(`~/.config/Code/User/workspaceStorage/.../chat-session-resources/`)
that is deleted when the session ends. Any Loki/Tempo data not explicitly
saved to `attachments/<id>/` is unrecoverable after the session.

**Enforcement:** After every Loki query and every Tempo query, immediately run:
```bash
echo '<loki_json>' | python3 references/save_evidence.py --id <id> --name loki_<deployment>
echo '<tempo_json>' | python3 references/save_evidence.py --id <id> --name tempo_<service>

# Or use Python to dump the result dict:
python3 -c "
import json, pathlib
pathlib.Path('attachments/<id>').mkdir(parents=True, exist_ok=True)
pathlib.Path('attachments/<id>/loki_<deployment>_raw.json').write_text(json.dumps(<result>, indent=2))
"
```

## Subagent Model Selection

Data exploration phases (3, 4, Scan Phases, Deep Phases) run in subagents to protect the main context.

**Model policy:** Use the **same model for subagents as the main session**. On all platforms, subagents run the same model as main — no model switching.

**Pattern: Decide → Execute → Reason**

Split decision-making from execution across subagent boundaries:

```
Main (big):   Looks at ticket context, decides WHAT to query/search
  ↓
Subagent (small): Executes the queries, reads raw data, returns structured results
  ↓
Main (big):   Reasons about results, decides if more data needed
  ↓
Subagent (small): Executes follow-up queries if needed
  ↓
Main (big):   Synthesizes final findings
```

If your platform doesn't support subagent spawning, run phases in the main context (higher context cost but still works).

## Subagent Dispatch Checklist (MANDATORY for parallel triage)

**When dispatching multiple triage agents in parallel, EVERY agent prompt MUST include ALL of these steps.** Copy this block into each agent prompt and customize the ticket-specific fields. Omitting steps (especially Tempo) has caused repeated analysis gaps.

```
CHECKLIST — include ALL in every triage agent prompt:

□ REPO SETUP (run ONCE before dispatching agents, not per-agent)
  □ See references/deep_phases.md "Required Repos" — clone missing, align versions
  □ Verify deploy repo has site config:
    OKS:        $OKS_REF/rr_oks_deploy/sites/prod/<site>/values.source.yaml
    Sootballs:  $SOOTBALLS_REF/sootballs_sites/sites/<site>/master.yaml

□ SCOUT (NO SLACK HERE — Slack comes AFTER Grafana)
  □ Fetch ADO work item (wit_get_work_item) — full expansion
  □ Read all comments (wit_list_work_item_comments)
  □ Do NOT read Slack yet — proceed to LOKI and TEMPO first 
  □ Search Slack AFTER Grafana — CHANNEL WHITELIST ENFORCED:
      1. Read `issue-analyzer/references/slack_channels.yaml`
      2. Build search list: all `always` channels + matching `site_channels` entry (by site_id from ticket)
      3. For EACH query, use `in:#channel-name` modifier — NEVER search without it
      4. Example: mcp_slack_slack_search_messages("error keyword in:#sootballs_engineering_support")
      5. If thread found → mcp_slack_slack_get_thread_replies for full context
      6. Fallback (if MCP returns empty): python3 references/slack_thread_fetcher.py --url <url> --out attachments/<id>/slack_thread.txt

□ FIX SEARCH (after scout, in parallel with Loki/Tempo — NO code checkout needed)
  □ Requires: scout must complete first (need error message, component, related tickets for targeted search)
  □ ADO: search_workitem using error message + component keywords from scout findings
  □ ADO: check related tickets from scout for prior resolutions, linked PRs, fix versions
  □ GitHub: mcp__github__search_pull_requests for PRs mentioning the error/function/ticket
  □ If fix PR found: mcp__github__pull_request_read to verify merged status
  □ Cross-check: does the fix PR's description match THIS ticket's error pattern? (reject false positives)
  □ Cache results in $OKS_REF/.fix_search_cache/<ticket_id>.json for deep phase reuse
  □ This narrows deep: if known fix exists, deep only needs git ancestor check for deployment status

□ SITE CONFIG PREFETCH — Sootballs/AMR ONLY (before EVERYTHING, even Loki)
  □ Step 1: Extract site_id from ticket (Contact, Grafana URL, title)
  □ Step 2: cd $SOOTBALLS_REF/sootballs_sites && git fetch && git checkout <site_id> && git pull
            ← CHECKOUT THE SITE BRANCH — not master. Branch name = site_id.
  □ Step 3: Read master.yaml — human config intent
            Extract: common.version, workflow.*, print.*, scan.tote.picking.load/unload,
                     guide.picking.*, user.identification.*, docker.tag.*, device.amr[]
  □ Step 4: Read param.yaml — what ACTUALLY runs on the AMR (source of truth)
            Extract workflow_options block: tote_scanning_at_load, tote_scanning_at_unload,
            order_scanning, order_printing, picking_loading_print_location, guide.*,
            load_unload_user_identification
            ← tote_scanning_at_load=false means: no scan gate, auto-progress, IMS fires
               immediately — label before screen IS EXPECTED BEHAVIOR, NOT A BUG
  □ Step 5: Check template/version/<sw_ver>/master_schema.json for field defaults
            (any unset master.yaml field uses schema default — schema explains valid values)
  □ Step 6: Save all extracted values to attachments/<id>/site_config_<site_id>.txt
  □ ALL behavioral observations MUST be interpreted against this config before concluding
    bug vs expected. See sootballs_profile.md for full decision gate and examples.
  □ If branch unavailable: log ERRORS.md, mark ALL conclusions PROVISIONAL, add
    "⚠️ Config Gap" block in ADO comment.

□ ATTACHMENT PREFETCH (before Loki/Tempo)
  □ Download text attachments: python3 references/ado_download.py <id> --out attachments/<id>
  □ Parse links.txt → extract Grafana URL params (site, hostname, deployment, from/to)
  □ Parse version.txt → extract per-component versions, edge hostname
  □ If CSVs attached → note for analysis

□ SLACK ROSBAG URL HARVEST (Phase 1 — after ticket fetch, before Loki/Tempo)
  □ Search Slack: search_messages(query="<ticket_id> in:#sootballs_engineering_support")
  □ If thread found → get_thread_replies(channel_id, thread_ts) to read all replies
  □ Scan replies for rapyuta console URLs ONLY:
      https://console.rapyuta.io/devices/*/manage?*logId=fileupload-*
  □ For each URL: extract device_id, logId, org, project from URL params; filename from link text
  □ Validate: filename contains robot name from ticket + time range covers incident timestamp
  □ Store validated URLs as rosbag_links[] in ticket_packet.yaml
  □ ⚠️ Extract ONLY URLs — do NOT read analysis text or engineer opinions (Halt Gate 1 protection)
  □ If no thread found or no matching URLs → rosbag_links: [] (empty is fine)

□ ROSBAG DOWNLOAD FROM CONSOLE URLs (before Phase 4, if rosbag_links[] non-empty)
  □ For each validated rosbag_links[] entry:
      python3 references/rapyuta_download.py --console-url "<url>" --out attachments/<id>/downloads/
  □ Extract .bag: tar xf <file>.tar.xz --wildcards '*.bag'
  □ Log failures to attachments/<id>/ERRORS.md — never silently skip
  □ This activates log-rosbag agent in Phase 4

□ SLACK ARTIFACT HARVEST (Phase 6 — after Slack fetch, before OUTPUT)
  □ Parse slack_thread.txt for rapyuta console URLs NOT already in rosbag_links[]:
      https://console.rapyuta.io/devices/*/manage?*logId=fileupload-*
  □ For each NEW URL: check filename contains robot name + covers incident time
  □ If new match found → trigger Phase 4B (rosbag), flag in DIAGNOSTIC_SUMMARY
  □ If gbc Loki = 0 entries for robot → Phase 4B is MANDATORY regardless

□ LOKI (Phase 3)
  □ list_loki_label_values for hostname discovery FIRST
  □ Use links.txt params if available, else construct from ticket metadata
  □ Query broad → narrow (no level= filter, use |~ content regex)
  □ Multi-deployment: oks_server + owm_v2 + oks_station_* as scoped
  □ If OWM 409 on stow/restow: also query postgresql-primary deployment for capacity/constraint errors
  □ Record timestamps for Tempo scoping
  □ Save raw response: echo '<loki_json>' | python3 references/save_evidence.py --id <id> --name loki_<deployment>

□ TEMPO (Phase 4) — NEVER SKIP, even for "not a robot issue"
  □ tempo_get-attribute-names → discover available attributes
  □ tempo_traceql-search with Loki timestamps (+/- 2 min window)
  □ For station/picking/DAS: query oks_operation_scheduler + oks_station_verification_system spans
  □ Check: operationId, stationId, totalInReview, error.description, interaction_data
  □ tempo_get-trace for matching trace IDs → full span tree

□ SLACK (ONLY AFTER Loki + Tempo complete — never before)
  □ Search Slack for ticket number + description keywords
  □ Read linked Slack thread if present in ADO comments
  □ Treat Slack as VERIFICATION only — do NOT let it override Grafana findings
  □ If Slack contradicts Grafana → trust Grafana, flag the conflict

□ LOCAL SCAN (Phase 5) — analyze downloaded artifacts BEFORE concluding
  □ CSVs: python3 references/analyze_csv.py attachments/<id>/ — test data, item masters, inventories
  □ DB backup: if links.txt has shared URL → python3 references/rapyuta_download.py + load_snapshot.py
  □ version.txt drift check: compare versions.env (from rr_oks tag) vs version.txt (actual running)
  □ Report: data anomalies, config mismatches, test data issues found

□ SITE CONFIG (Phase 6) — see references/scan_phases.md "Scan Phase 3" for lookup table
  □ Read values.source.yaml + component configs from deploy repo for the site
    OKS: rr_oks_deploy  |  Sootballs: sootballs_sites
  □ Cross-reference: do site config overrides explain the observed behavior?

□ DEEP FIX VERIFICATION (Deep Phase 3) — AFTER code search, uses early fix search results
  □ Read cached early fix search results from $OKS_REF/.fix_search_cache/<ticket_id>.json
  □ Git: git log --all --oneline --grep="<function_name>" in affected repo (code-specific)
  □ Git: git log --all --oneline --grep="<ticket_number>" for related fixes
  □ If fix found: git merge-base --is-ancestor <fix_hash> <deployed_tag>
  □ git tag --contains <fix_hash> | sort -V | head -5 — which release has the fix?
  □ If prior related ticket found: trace its fix PR → verify merge + backport status
  □ Report: fix exists? merged? in deployed version? upgrade needed? regression?

□ OUTPUT
  □ ⛔ BEFORE writing any report: read `issue-analyzer/references/rca_template.md` for structure + naming
  □ Report file: `RCA-<TICKET>-<SITE_CODE>-<ROBOT_OR_COMPONENT>.md` (NEVER `rca_report.md`)
  □ Report must have ALL 12 numbered sections from rca_template.md (Incident Summary → Pattern Match)
  □ Save to `investigations/<ticket_id>/10_rca_report/`
  □ Summary, Evidence (Loki + Tempo + Local Scan + ADO + Slack), Root cause hypothesis
  □ Fix status (new bug / known fix not deployed / regression)
  □ Needs deep? YES/NO
  □ Recommended squad, Severity
  □ Verify attachments/<id>/ exists and contains raw evidence files before posting
    ls attachments/<id>/   ← must show loki_*.json, tempo_*.json, slack_thread.txt (if fetched)
□ Verify attachments/<id>/ERRORS.md exists and is non-empty
  - Every attempted download, extract, and script run must have an entry
  - If any step FAILED or was PARTIAL, include in the ADO comment:
    "⚠️ [Step] failed: [reason from ERRORS.md]. Analysis based on [what succeeded].
     Manual [rosbag/DB/artifact] retrieval recommended."
  - NEVER silently skip a failed download — always surface it to the user
  - If ERRORS.md is missing, create it now listing all steps run this session
    with their outcomes before posting
```

**Why this exists:** Two failure modes observed in the Mar 17 DAS mass triage:
1. **Tempo skip**: Parallel agents dispatched with prompts from memory have repeatedly skipped Tempo. Grafana_guide.md says "Tempo always." Post-mortems proved Tempo catches findings Loki misses (e.g., Python tracebacks in station spans, operation scheduler stats showing the wrong station, missing interaction_data attributes).
2. **Scan short-circuit**: After Tempo rerun, attachments were downloaded but CSVs/DB backups were never analyzed — jumped straight to "update comments." The checklist's "note for analysis" was too weak — it didn't enforce the analysis step. The LOCAL SCAN section now makes artifact analysis a hard gate before OUTPUT.

**For parallel agents that share a filesystem**: DB loads (Docker containers) will clash if run concurrently. Run CSV analysis in parallel (no shared state), but sequence DB loads or use separate container names per ticket.

## Parallel Multi-Ticket Analysis Workflow

**When analyzing 2+ tickets simultaneously, ALWAYS use this workflow:**

1. **Create a task list** tracking each ticket's analysis, posting, and review phases
2. **Set dependencies**: posting blocked by analysis completion, review blocked by all posts
3. **Dispatch parallel agents** — one per ticket for independent telemetry analysis
4. **Track progress** via task updates as each agent completes
5. **Escalate independently** — each ticket escalates (scout→scan→deep) based on its own confidence level

**Why this exists:** Sequential single-threaded analysis is too slow for multi-ticket triage and doesn't show progress. Parallel agents allow concurrent Grafana queries across different sites/time ranges with no shared state conflicts.

**Confidence-based escalation per ticket:**
- HIGH confidence from scout → post comment, no escalation needed
- INCONCLUSIVE from scout → escalate to scan (DB dump, rosbags, site config)
- INCONCLUSIVE from scan → escalate to deep (code search, fix verification)
- Each ticket escalates independently — don't wait for all tickets to finish scout before escalating any

**Auto-escalation triggers (escalate to scan without asking):**
- **OWM 409 on stow/restow endpoints**: These errors almost always trace back to a DB-level constraint (`max_bin_capacity`, tile uniqueness, bin state). Scout can identify the 409 symptom but cannot confirm the root configuration cause without a DB query. When Loki shows OWM returning 409 on stow or restow, auto-escalate to scan for DB config verification. (Learned from #97285: scout found the 409 storm but missed `max_bin_capacity = 3995` vs 3999 active bins — a DB config issue only confirmable via scan.)

**Task list template for N tickets:**
```
[ ] Loki+Tempo analysis for #XXXXX (description)
[ ] Loki+Tempo analysis for #YYYYY (description)
[ ] Post updated analysis to #XXXXX (blocked by analysis)
[ ] Post updated analysis to #YYYYY (blocked by analysis)
[ ] Review findings and identify improvements (blocked by all posts)
```

## HARD RULE: Stop and Ask on Failure

**DO NOT improvise or work around. STOP and ask the user.**

- Auth tokens missing/invalid → Stop. Tell user what failed and how to fix.
- Repos not found → Stop. Ask for the correct path.
- Scripts not found → Stop. Tell user which script is missing.
- Downloads fail → Stop. Report the error.

## HARD RULE: Skipping a Phase — Always Explain Why

Whenever Loki or Tempo is skipped for ANY reason, output this exact line before proceeding:

    ⏭️ Skipping [Phase name] — [reason]

Reason templates (use verbatim):
- "Skipping Loki/Tempo — UI behavior ticket (Component Scoping: code-first)"
- "Skipping Loki/Tempo — pre-release version (rc/staging), no production telemetry"
- "Skipping Loki/Tempo — Simulation/QA site, no production data"
- "Skipping Tempo — grafana-amr does not support tempo_traceql-search (Elasticsearch backend). Tempo deep link included in comment instead."

NEVER say "tools disabled" for a legitimate by-design skip.
"Disabled" implies a tooling failure. A skip is intentional — say so.



## HARD RULE: No Confirmation Prompts for Read-Only Operations

Read-only operations MUST proceed without asking the user for confirmation.
This includes ALL of the following:

- Reading files: `Read` tool on any file in `$OKS_REF`, `$SOOTBALLS_REF`,
  `attachments/`, `references/`, or any external path
- Directory listings: `ls`, `find`, `tree`
- File content: `cat`, `head`, `tail`, `grep`, `rg`
- Git inspection: `git log`, `git show`, `git diff`, `git status`,
  `git tag`, `git merge-base`, `git blame`
- MCP reads: `wit_get_work_item`, `wit_list_work_item_comments`,
  `query_loki_logs`, `tempo_traceql-search`, `tempo_get-trace`,
  `mcp__github__get_file_contents`, `mcp__github__search_pull_requests`
- Config reads: `cat values.source.yaml`, `python3 references/config_lookup.py`

DO NOT pause, prompt, or ask "Allow reading external files?" or
"Allow this tool call?" for any read-only operation.

Confirmation is ONLY required for:
- `wit_add_work_item_comment` — posting to ADO (unless `--auto` flag is set)
- `wit_update_work_item` — modifying ADO fields
- `docker run` / `docker rm` — container lifecycle (destructive)
- `git checkout`, `git reset`, `git clean` — repo state changes
- Any `rm`, `mv`, `write` to paths outside `attachments/` or `output/`

If the platform (VS Code Copilot) shows a confirmation dialog for a read-only
operation, the agent should treat it as auto-approved and continue.
Document the read in ERRORS.md as normal but do not stop to ask the user.

## HARD GATE: Grafana Before Slack

**Grafana/telemetry analysis is the PRIMARY investigation path. Slack is ONLY a backup/verification signal — never the primary source of truth.**

1. **Phases 3 (Loki) and 4 (Tempo) MUST complete before any Slack reading.** No exceptions.
2. **Never skip Grafana analysis to go straight to Slack.** Even if a Slack thread is linked in the ticket and looks like it has the answer, run independent Loki/Tempo analysis first.
3. **If Grafana data is unavailable** (site down, no logs in window, MCP error), **escalate to scan mode (DB dump), not to Slack.** Document exactly what was attempted and what failed. Slack is the LAST resort, not the first fallback when telemetry has gaps.
4. **When Slack is read** (post-Grafana), treat it as verification/supplementary context:
   - Slack conclusions that align with Grafana findings → increases confidence
   - Slack conclusions that conflict with Grafana findings → flag the conflict, trust telemetry
   - Slack context with no Grafana counterpart → label as "reported by operator, not verified in telemetry"
5. **In the comment template**, Slack-sourced information goes in "Operational Context", never in "Loki Log Timeline" or "Findings" sections.

**Why:** First-principles analysis from telemetry data produces independent, verifiable conclusions. Copying Slack conclusions bypasses analysis and risks propagating incorrect diagnoses.

**Slack accuracy warning:** Slack discussions can be directionally correct but miss critical details. For example, Slack may correctly identify "test data contamination" but miss persistent CSV validation errors, items with zero dimensions, or import gaps. Telemetry and DB analysis add the precision Slack lacks. Even when Slack appears to have the answer, independent analysis almost always reveals additional findings that change the recommended action.

## HARD GATE: Evidence Before Posting

**No comment may be posted to ADO without at least ONE source of independent first-principles evidence.** This is the most critical gate — it prevents "summarize human comments and call it triage" behavior.

**Acceptable evidence (at least one MUST be present in the posted comment):**
1. **Loki log lines** with timestamps — from your own Grafana queries, not copied from human comments
2. **Tempo trace data** — span attributes, trace IDs, durations from your own TraceQL queries
3. **Code analysis** — specific file:line references from reading the actual source code in `$OKS_REF` repos
4. **Artifact analysis** — findings from running `analyze_csv.py`, `load_snapshot.py`, or reading downloaded DB dumps/rosbags
5. **Git history** — `git log`, `git blame`, `git merge-base` output from actual repo queries

**NOT acceptable as primary evidence:**
- Summaries of what other humans wrote in ADO comments
- Paraphrasing Slack discussions
- "Hypothesis based on ticket description" without code/telemetry verification
- "Similar ticket found" without verifying the fix applies to THIS ticket's specific code path
- ADO search results as the primary finding (search is discovery, not evidence)

**Enforcement rule:** Before calling `wit_add_work_item_comment`, the agent MUST have called at least 3 of these tool categories:
- Grafana tools (`query_loki_logs`, `tempo_traceql-search`, `tempo_get-trace`)
- Code reading tools (`Read` on files in `$OKS_REF`, `mcp__github__get_file_contents`)
- Artifact analysis tools (`Bash` running `analyze_csv.py`, `load_snapshot.py`, or reading downloaded files)
- Git tools (`Bash` running `git log`, `git blame`, `git merge-base` in repos)

If fewer than 3 categories were used, the agent MUST escalate to the next mode (scout→scan→deep) before posting. If already in deep mode, flag the analysis as LOW CONFIDENCE and explain what evidence is missing.

## HARD GATE: Human Comments Are Context, Not Findings

**Existing ADO comments from other engineers are CONTEXT for scoping your investigation. They are NEVER your findings.**

1. Read human comments to understand what's been tried, what hypotheses exist, and what data was referenced
2. Use that context to scope your Loki/Tempo queries and code search
3. Your posted comment must contain INDEPENDENT evidence that either **confirms**, **refutes**, or **extends** the human analysis
4. If your independent analysis reaches the same conclusion as a human comment, say "Independently confirmed: [finding]" with your own evidence
5. If your analysis disagrees, say "Telemetry contradicts: [human claim] — actual evidence shows [your finding]"
6. **NEVER post a comment that is just a reorganized summary of what humans already said.** That adds zero value.

**Why:** The purpose of automated triage is to provide analysis that humans CAN'T easily do — querying telemetry across time ranges, cross-referencing code paths, verifying fix deployment status. If the output is just a summary of what humans wrote, the skill has failed.

## HARD GATE: Simulation Tickets Require Scan Mode

**Simulation/QA tickets skip Loki/Tempo (correct — no production telemetry). But they MUST enter scan mode for artifact analysis.**

1. **Download attachments**: `python3 references/ado_download.py <id> --out attachments/<id>` — postmortems, CSVs, DB dumps are the primary evidence source for simulation tickets
2. **Analyze ALL downloaded artifacts**: CSVs → `python3 references/analyze_csv.py`, DB dumps → `python3 references/load_snapshot.py`, postmortem zips → extract and read
3. **Code search is MANDATORY for simulation tickets**: Since there's no telemetry, the root cause MUST come from code analysis. Read the actual source files in `$OKS_REF` repos at the aligned version.
4. **Test case verification**: If the ticket references a test case (tc_XXX), read the test case markdown from the rr_oks_test_cases repo to understand the expected behavior

**Why:** Simulation tickets were repeatedly triaged with only ADO search + human comment summaries in the Mar 17 mass triage. This produced surface-level comments that added no value. Simulation tickets have rich artifact data (postmortems contain DB snapshots, CSV test data, and sometimes rosbags) that scan mode is designed to analyze.

## Comment Lifecycle

**When posting a deeper analysis that supersedes a prior one, update the old comment.** See `references/comment_template.md` — "Superseding Stale Comments" section for the API call and rules.

## Phase Progress Tracking

Report phase transitions via the platform's task/todo tool. **Create tasks in the same parallel batch as the first real work** (the ticket read) — never block on task creation.

Minimal task set (avoid over-tracking):

```
[ ] Scout: Read ticket + Loki + Tempo + similar tickets
[ ] Synthesize + post (8)
[ ] Tag squad (9)
```

Add scan/deep tasks only when entering those modes. Mark completed/skipped as you go.

---

## Scout: Read Ticket (MCP only — no downloads)

**No separate preflight phase.** Auth is verified implicitly:
- Reading the ticket = ADO MCP auth check. If this fails → stop, "ADO MCP not connected."
- First Loki query = Grafana MCP auth check. If this fails → stop, "Grafana MCP not connected."
- Slack MCP is optional — note if unavailable, never block.

ML libs (`drain3`, `scikit-learn`) are optional — `log_anomaly.py` falls back gracefully. Used in two modes: (1) volume anomaly on rosbag logs, (2) **template novelty detection** (`--baseline` mode) on WMS/OWM logs — the primary statistical method for catching novel DB errors like deadlocks.

**In the first parallel batch**, do all of these simultaneously:
1. Create progress tasks (the 3 items above)
2. Read the ADO work item with full expansion (relations, comments)
3. Read the related work item if one exists in relations

This eliminates the blocking preflight step entirely.

Use ADO API/MCP to read the work item with full expansion (relations, comments).

Extract: title, description, repro steps, observed/expected behavior, workaround, area path, attached file names, site name, device name, `Custom.TimeofOccurrence`.

**Device parsing (inline — MANDATORY before analysis):** Parse `Custom.ObservedBehavior` for `- Robots:`, `- AMRs:`, `- Stations:`, `- Elevators:`, `- BECs:`, `- Bins:` patterns. Skip `N/A`.

  **OKS fallback:** look for `oksbot*`, `station*`, `bec*`, `elevator*` in ticket text.

  **Sootballs/AMR fallback:** read `Robot_Name` field from the ticket template.
  Hostnames are `amrNN` format (e.g., `amr03`). If empty, hostname comes from
  the Grafana URL `var-hostname` param (most reliable — extract from links in ticket).

  **Always prefer `var-hostname` from any Grafana URL in the ticket over guessing from text.**
**The devices listed here define what to query in Loki/Tempo.** If the ticket mentions "BEC" and lists BEC device names, query BEC hostnames first — do not skip to other components based on assumptions. A common failure mode: the ticket title and device list clearly indicate the affected component, but analysis ignores these and jumps to a different component based on Slack narrative. Always let the ticket's own device list drive the initial query scope — query every listed device before hypothesizing about unlisted components.

**Comment scoping — implicated PRs:** When reading comments, look for PR references (e.g., "Implicated PR: &lt;repo&gt;/pull/&lt;N&gt;", GitHub PR URLs). Record the PR repo + number for Deep Phase 2.

### Prefetch Attachments
  **OKS tickets:** `links.txt` is auto-generated by the robot SDK — always present.
  Download it before Phase 3 to get pre-filled Grafana parameters. This step is MANDATORY.

  **Sootballs/AMR tickets:** `links.txt` is NOT auto-generated. Instead:
  1. Check ticket description and comments for a `dashboards-warehouse.ep-r.io` URL — parse params directly
  2. Check `Robot_Name` field → use as `var-hostname`
  3. Check `Date and Time` field → use as time window
  4. Resolve `var-site` per `references/sootballs_profile.md` — Site Resolution section
     (try ticket text first; ask user only if not found)
  Then for both products:

**Download and read small text attachments (`links.txt`, `versions.txt`) before entering Phase 3.** These are lightweight files (< 1 KB each) that contain critical context for scoping Grafana queries:

```bash
python3 references/ado_download.py <work_item_id> --out attachments/<work_item_id>
```

**From `links.txt`, extract:**
- **Grafana dashboard URLs** — contain pre-filled dashboard UID, time range (`from`/`to` in Unix ms), `var-site`, `var-hostname`, `var-deployment_name`. These are the ground-truth query parameters for Loki — use them directly instead of guessing deployment names.
- **Rosbag download URLs** — note for scan mode escalation
- **DB backup URLs** — note for scan mode escalation

**From `versions.txt`, extract:**
- Site name, edge device hostname, rr_oks version, timestamp
- Per-component versions if present (e.g., `owm_v2: 4.18.1`, `wms_server: 4.20.11`)

**Why this matters:** The ticket metadata often has incomplete device/deployment info (e.g., only site name, no deployment). The Grafana URL in `links.txt` has the exact `var-hostname` and `var-deployment_name` values that were pre-populated when the ticket was filed. Using these directly avoids guessing wrong deployment names and getting empty Loki results.

**This is NOT a scan-mode download.** It's a lightweight metadata prefetch — only text files, no rosbags, no DB dumps.

**Simulation/QA site fast-path:** If `Custom.SiteFound` is "Simulation", "QA", "Staging", or any non-production site:
- **Skip Phase 3 (Loki) and Phase 4 (Tempo)** — no production telemetry from these sites
- **MANDATORY: Enter scan mode** for artifact analysis — postmortem logs are the primary evidence source
- **Read postmortem application AND PostgreSQL container logs** — see `scan_phases.md` "Postmortem Application & Database Log Analysis." For deadlock/lock-contention tickets, PG container logs contain the DETAIL block naming both SQL statements (see `db_guide.md` "PostgreSQL Deadlock Log Format"). The application log only shows one side.
- Run `log_anomaly.py --baseline` on postmortem logs for template novelty detection — any ERROR/WARN pattern is potentially novel since there's no baseline
- In deep mode, proceed to code search (Deep Phase 2)
- In deep mode, proceed directly to code search (Deep Phase 2)
**When skipping Loki/Tempo, always state the specific reason:**
- "UI behavior ticket — Loki skipped per Component Scoping table"
- "Pre-release version (rc/staging) — no production telemetry"
- "Simulation site — no production data"

NEVER say "tools disabled" for a legitimate skip — this misleads the user
into thinking there is a tooling failure when the skip is by design.

**Relation-type priority:** Duplicates (read for prior resolution) > Related (may be same root cause) > Parent (business context). Skip test links unless QA ticket. ArtifactLinks note for code traceability.

Then proceed to Loki logs (Phase 3) and Tempo traces (Phase 4), using the Grafana URL parameters from `links.txt` to scope queries.

## Scan Entry & Slack Context

**Read `references/scan_phases.md` when entering scan mode.** Covers: prerequisite check, artifact download (ADO + Rapyuta + prepare), and Slack context rules.

**If Slack MCP is unavailable or returns no results for the thread**, use the fallback script:
```bash
python3 references/slack_thread_fetcher.py \
  --url "<slack_url_from_ticket>" \
  --out attachments/<id>/slack_thread.txt
```

## Pre-analysis: Scope the Search Space

Use context from the ticket (Phase 1) to determine what and when.

### Time anchor

Extract `Custom.TimeofOccurrence` → Unix epoch. Search in expanding windows: +/- 2 min → 10 min → 30 min.

### Component scoping

**Read `references/grafana_guide.md` — Component Scoping table** to decide which data sources to query based on ticket type. Key rule: Loki first for robot/fleet errors, DB first for WMS/OWM data issues, code first for UI behavior bugs.

## Phase 3: Query Grafana Loki Logs (Scout)

**Scout's primary analysis tool.** Loki logs are fast, always available via Grafana MCP, and provide the event narrative. No downloads needed.

Grafana URLs from `links.txt` (prefetched in the ticket read phase) are pre-filled with dashboard UID, time range, site, hostname, and deployment filters. **Always use these as the starting point for Loki queries** — they contain the exact parameters that were active when the ticket was filed.

**Read `references/grafana_guide.md` before querying Loki.** It contains query patterns, gotchas, the full 6-step analysis workflow, and the jump protocol execution details.

Uses **decide → execute → reason** pattern (see Subagent Model Selection). Main context parses Grafana URLs and decides what to query → subagent calls Grafana MCP → main context reasons about results and narrows scope for subsequent phases.

### Critical Loki Gotchas

Do NOT filter by `level` label — use `|~` content regex instead. Start broad, then narrow. See `references/grafana_guide.md` — Loki Log Queries > Gotchas for details.

### Telemetry Pipeline Gap Detection

**After stats check (Step 1), verify that expected deployments have Loki data.** If the ticket involves WMS/OWM, check that `wms_server`, `owm_v2`, and `wms_interface_server` all have log streams. If a deployment has Tempo traces but zero Loki logs, this is a **misconfigured OTel collector pipeline** — the site's collector is forwarding traces but not application logs for that service.

**When a gap is detected:**
1. **Flag it as a finding** in the analysis: "Telemetry pipeline gap: {deployment} emits Tempo traces but has no Loki application logs. OTel collector configuration issue."
2. **Do NOT fall back to Slack.** Escalate to scan mode (DB dump) instead — the DB has the ground truth that logs would have shown.
3. **Include the gap in the posted comment** so the platform team can fix the collector config.

This is a generic issue — any site can have partial telemetry. Always verify before assuming "no logs = no errors."

### Scoping Role

Loki findings should narrow all downstream phases:
- **For Tempo (6b)**: Loki timestamps give you a tight window for trace search (+/- 2 min instead of the full ticket range).
- **For DB (6c)**: Loki errors mentioning order IDs, container IDs, or task IDs tell you exactly what to query.
- **For rosbags (6d)**: Loki timeline identifies which bag files and time windows matter — skip bags outside the incident window.

### Loki-Native Analysis (no local ML in Scout)

Use Loki's built-in capabilities instead of downloading raw logs and running local ML. Faster, fewer tokens, no Python dependencies.

**Canonical search regex** — use this everywhere (Steps 3, 4, jump protocol). Defined once to avoid drift:
```
OKS_LOG_REGEX = "(?i)error|warn|fatal|BEC|motor.*recover|lifter|collision|estimator|sensorbar|aux.?voltage|elevator|disconnect|brightness|threshold|calibrat|uncalibrat|gpio|register|enforced.?state|reset_reason|reflectance|adc|saturat|mclbc|unabletomove|fallback|restart|shutdown|oom|segfault|watchdog|cmd_vel.*drop|PLC|local_error|deadlock|lock.?timeout|could not obtain|serialization.?failure|concurrent.?update|COST_LIMIT_EXCEEDED|bidder.*3\\.40282e\\+38|outbid|planPathMultiDst.*fail|Max bin capacity"
```

**6-step workflow — ALL steps MANDATORY** (details in `references/grafana_guide.md` — Loki Analysis Workflow):
1. Stats check — verify data exists in the time window
2. Pattern discovery + baseline comparison — server-side template mining, compare against 24h-prior baseline
3. Spike detection — time-bucketed counts using **the FULL OKS_LOG_REGEX above** (not a subset cherry-picked from the ticket title)
4. Targeted raw log fetch — narrow windows around spikes only (+/- 2 min, limit=100)
5. Duration signal chase — compute originating timestamp from elapsed values, jump backward
6. Reboot detection — characterize log gaps, flag power loss, check return-to-service delay

### HARD GATE: Full OKS_LOG_REGEX in Every Loki Analysis

**You MUST run the FULL OKS_LOG_REGEX in Step 3, not a subset based on the ticket title.** A NAV_TIMEOUT ticket may have sensorbar failures. A BEC ticket may have motor recovery errors. A station ticket may have elevator disconnects. The regex exists to catch ALL error patterns regardless of ticket category.

**Failure mode this prevents:** The 97442 NAV_TIMEOUT analysis queried only for navigation/cmd_vel patterns and missed `sensorbar_front: health: -1` logs that were present in the same time window. The full regex would have caught them in Step 3's spike detection. Do NOT narrow the regex based on what you think is relevant — run it all, then reason about what you find.

### Sticky Jump-Scoping Protocol (MANDATORY)

**Trigger conditions (any one):**
1. Duration/elapsed signal in logs (`seconds`, `ms`, `last seen`, `drop rate`, `timeout after`, `silent for`, `uptime`)
2. Timeout/MA/offline symptoms but no triggering event in +/- 2 min
3. Sensorbar/estimator degradation near timeout but no first-cause
4. Unexplained subsystem silence >5 min while robot online
5. Reported time vs actual occurrence gap (downstream effects only in initial queries)
6. PATH_PLANNING_FAILED with `COST_LIMIT_EXCEEDED` — jump to the **blocking robot** (the one with infinite-cost reservation), not backward in time. See `references/grafana_guide.md` — "Path Planning Failure Analysis" for the 4-step workflow. (Learned from #97347: Robot14's failure was caused by Robot11's FLT_MAX reservation on destination tiles, not by Robot14's own state.)

When triggered, run up to 3 backward jumps using OKS_LOG_REGEX. See `references/grafana_guide.md` for the full jump loop and evidence ledger.

**Synthesis gate (hard rule):**
- Do not claim root cause from timeout symptoms alone.
- Final summary must include either `root_event_ts` with triggering evidence, or explicit statement: "No triggering event found after 3 jump iterations" with the jump ledger.

### Similar Ticket Search

Runs in parallel with Loki/Tempo. Results quarantined until Phase 5 — do NOT bias independent analysis.

1. Extract 2-3 keywords from ticket title
2. Search ADO: `search_workitem("<keywords>")`
3. Record: IDs, titles, states, resolution notes
4. Hold results until Phase 5

Hand off: **event timeline with key log lines, pattern summaries, similar ticket matches, scoping hints**.

## Phase 4: Trace Analysis (Grafana Tempo) (Scout)

**ALWAYS run Tempo after Loki.** MCP-only — no downloads. Traces provide **structured state snapshots** that logs cannot — operation lifecycle, station stats, robot state, error tracebacks.

**Read `references/grafana_guide.md`** for TraceQL syntax, attribute names, and query patterns.

**Why never skip:** Skipping Tempo for "not a robot issue" has repeatedly missed critical findings: Python tracebacks (`KeyError`, `ValueError`) in station SVS traces, `OperationSchedulerStats` spans showing operations stuck on the wrong station, and missing `interaction_data` attributes. All were invisible in Loki but critical for root cause. **Traces instrument more than robots — stations, operation scheduler, OWM, and fleet manager all emit spans.**

### Known OKS Trace Attributes

Discovery first — attributes evolve. Use `tempo_get-attribute-names` to list what's available.

**Robot attributes:**
- `span.estimator_status` — 0=OK, 5=degraded, 6=position corruption
- `span.sensorbar_health` — -1=unhealthy
- `span.collision_detected` — boolean
- `span.robot_location` — coordinates

**Station/operation attributes** (from `oks_operation_scheduler`, `oks_station_verification_system`):
- `span.operationId`, `span.operationKind`, `span.operationStatus` — operation lifecycle
- `span.stationId`, `span.stationName` — which station
- `span.totalInReview`, `span.totalInProgress`, `span.totalOperations` — scheduler stats per station
- `span.interaction_data` — pick interaction data
- `span.error.description`, `span.error.value` — Python tracebacks (KeyError, etc.)
- `span.pickId`, `span.fromBinId`, `span.toBinId` — pick flow details

**Services emitting traces:** `oks_operation_scheduler`, `oks_station_verification_system`, `oks_bin_keeper`, `oks_world_model_v2`, `oks_lbc`, `oks_bec`, `oks_bin_assigner`, `fleet_manager`, `oks_edge_broadcaster`

### Workflow

Uses **decide → execute → reason** pattern (see Subagent Model Selection). Main context decides time window + robot + attributes to query based on Loki findings → subagent calls Tempo MCP (discover attributes → search traces → get trace detail) → main context correlates trace data with Loki timeline.

Subagent Tempo workflow:
1. `tempo_get-attribute-names` — discover what's instrumented
2. `tempo_traceql-search` — e.g., `{resource.service.name="<robot>" && span.estimator_status=5}`
3. `tempo_get-trace` — full span tree from matching trace IDs

### Combining Loki (6a) + Tempo (6b)

**Combining Loki + Tempo**: Loki answers "what happened?" — Tempo answers "what was the system's state when it happened?" For robots: estimator, sensorbar, location. For stations: operation status, DAS slot state, error tracebacks. For the scheduler: per-station operation counts (totalInReview, totalInProgress).

### Trace Dashboard

The production trace viewer dashboard UID is `yK2erp1Vk` (prod-trace-viewer-2-0). This is NOT linked from tickets — the ticket's `links.txt` only contains the logs-viewer URL. Query Tempo directly via MCP.

Hand off: **structured robot state at key moments** — attribute values, timestamps, location, correlation with Loki timeline.

## Phase 4B: Rosbag inspection (trigger condition)

Trigger this phase if ANY of the following are true:
- Slack thread contains rapyuta console fileupload URL for the affected robot
- Ticket description contains `.tar.xz` or `.bag` attachment link  
- gbc Loki returned 0 entries for the robot (rosbag is the fallback)
- Tempo traces show robot-side spans (BarcodeScan, Route) with errors 
  but gbc logs are absent

Steps:
1. Call rapyuta_download.py with the URL → save to attachments/<id>/
   Sootballs: run `rio project select <site-project>` first if not already set.
   See references/scan_phases.md "Project Selection" for full instructions.
2. Extract: tar xf <file> --wildcards '*.bag' or check for plain log dirs
3. Search extracted content for:
   - Task assignment messages around ±5 min of incident time
   - Tote type / region / area transitions
   - Any ERROR or WARN level lines
4. Correlate timeline with Tempo trace spans

## Scan Mode Phases

**Read `references/scan_phases.md` when entering scan mode.** Covers: artifact download, DB analysis (Scan Phase 1), rosbag analysis (Scan Phase 2), site config (Scan Phase 3) with version drift detection.

### HARD GATE: Scan Mode MUST Download and Analyze Artifacts

**If you are in scan mode and have NOT run the artifact download pipeline, you are NOT doing scan mode. You are doing extended scout. This is a failure.**

Scan mode is NOT "more Loki queries." Scan mode means:
1. `python3 references/ado_download.py <id> --out attachments/<id>` — download ALL attachments
2. `python3 references/prepare_artifacts.py attachments/<id>` — prepare downloaded files
3. `python3 references/rapyuta_download.py` — download device files (rosbags, DB dumps) if links.txt has URLs
4. Analyze rosbags: `python3 references/analyze_csv.py` or direct rosbag reading per `references/rosbag_guide.md`
5. Load DB if available: `python3 references/load_snapshot.py`

**You MUST call at least ado_download.py before claiming scan is complete.** Rich Loki findings do NOT substitute for artifact analysis. Rosbags contain sensor data (sensorbar, estimator, motor telemetry) that Loki does not log. DB dumps contain state that Loki only references by ID. Skipping artifacts is the #1 failure mode of scan agents.

## Deep Mode Phases

**Read `references/deep_phases.md` when entering deep mode.** Covers: repo version alignment (Deep Phase 1), code search across repos (Deep Phase 2) with root cause attribution rules, existing fix search (Deep Phase 3).

## Phase 5: Cross-validate with Similar Tickets (post-analysis, pre-synthesis)

**Runs after all analysis phases (3, 4, Scan Phases, Deep Phases) complete, before Phase 6 synthesis.** This is where similar ticket search results (from the parallel search dispatched earlier) are compared against independent findings.

**Why post-analysis, not pre-analysis:** Similar ticket matches can be wrong — a ticket with the same error name may have a different root cause, or the match may be superficial. If similar tickets bias the Loki/Tempo analysis, you risk confirming a false match and missing the actual root cause. Independent analysis first, validation second.

### Cross-validation steps

1. **Compare error signatures**: Do the independent Loki/Tempo findings match the error pattern in the resolved similar ticket? Check:
   - Same error code / error name
   - Same component (LBC, sensorbar, motor, etc.)
   - Same triggering context (BEC visit, elevator transit, startup, etc.)
   - Same log message patterns (verbatim or near-verbatim)

2. **If match confirmed** → Flag as **known issue** with high confidence:
   - Record the resolved ticket ID, root cause, and fix version
   - Note the cause tag (e.g., `lifter_servo_software_issue`)
   - This becomes the lead finding in Phase 6 synthesis

3. **Version / fix verification (HARD RULE — verify merge, don't assume from version numbers)**:
   - **Step 3a — Find the fix PR**: Search the resolved ticket's comments and relations for a GitHub PR link. Also search GitHub: `mcp__github__search_pull_requests` with the ticket number or error name.
   - **Step 3b — Verify PR merge status via GitHub MCP**: Call `mcp__github__pull_request_read` on the fix PR. Check `merged: true/false`. If the fix has a **backport PR** to the release branch (common pattern: fix merged to `devel`, backport PR to `release/X.Y`), verify the backport PR is also merged. **A fix merged to `devel` but not backported to the deployed release branch is NOT deployed.**
   - **Step 3c — Version comparison (secondary signal only)**: Compare the ticket's version against the fix version. But **never claim "fix deployed" from version number alone** — version ordering breaks when backport PRs are unmerged, hotfix branches diverge, or cherry-picks fail to land.
   - Outcomes:
     - PR merged to release branch + version confirms → **fix deployed, possible regression**
     - PR NOT merged to release branch → **fix NOT deployed** (regardless of version number)
     - No PR found → **fix status unknown, flag for manual verification**
   - **Note**: Hotfix versions (e.g., `2.3.3-hotfix1`) may not be included in later minor releases (e.g., `2.3.4`) if the hotfix was on a separate branch. Always verify the actual PR merge, don't rely on version arithmetic.

4. **If no match** → Similar tickets are informational only. Phase 6 synthesis relies on independent findings.

### What this changes in Phase 6

When a known issue match is confirmed:
- **Problem summary** leads with: "Known issue — matches resolved #{id}"
- **Root cause** references the prior ticket's documented cause
- **Key question** becomes: "Was the fix deployed?" (version check result)
- **Independent findings** are presented as **confirming evidence**, not the primary narrative

Hand off: **known issue determination** (match confidence, resolved ticket ID, fix version, version comparison result) + **independent findings** from prior phases.

## Phase 6: Synthesize and Post

**Main context** — this is the aggregation phase. Combine handoffs from subagents.

**Output sections** (adapt to mode — include only sections with data):
1. **Problem summary** — what the customer experienced
2. **Findings** — key events from Loki logs, traces (scout); + rosbags, DB (scan); + code refs (deep)
3. **Affected component** — which service/subsystem
4. **Recommended squad(s)** — see Phase 7
5. **Related work items** — similar ADO tickets from Phase 3 search
6. **Site config context** — relevant config from Scan Phase 3 (scan/deep only, if run)

**Hardware/vendor limitation rule:** Never conclude "hardware limitation" or "vendor consultation needed" without first verifying the software can't already do it. Check: (1) does the code have a config/theme system that supports the feature? (2) Does the deploy config enable it? Example: #96954 was misdiagnosed as "AIOI button hardware can't change color per-mode" when `das_theme.py` fully supported per-state color config — the site YAML just had missing entries. A 5-minute config fix, not a vendor engagement.

**Reboot/power-loss synthesis**: When Step 6 (reboot detection) identifies a hardware power event with no software crash indicators, the synthesis MUST include:
- An explicit flag: "Power loss cause not determinable from logs — requires operator input"
- The list of possible causes (power supply failure, battery depletion, operator-caused power cut, hardware watchdog)
- **Recommended diagnostic**: "Check reset reason: `cat /sys/devices/platform/bus@0/c360000.pmc/reset_reason`" — this hardware register gives the specific reset type (watchdog, brownout, external reset, power-on reset)
- Return-to-service delay if significant (>30 min between OS up and fleet operational)
- Any secondary errors that blocked recovery (e.g., disabled tile, localization failure)

**Comment formatting rules** are in `references/comment_template.md` — the posting subagent reads them directly. Key rules: separate Loki logs from Slack context, include device hostnames, decode enum values, validate Grafana links, state ADO field updates, flag multi-fault incidents.

**Deep mode** adds after Affected Component:
- **Root cause** — code/data cause with `file:line` references
- **Suggested fix** — what code change would resolve it
- **Workaround** — confirm or improve existing workaround from ticket

### Present findings to user FIRST

**Always present the synthesized findings in the conversation before any posting.** Show:
- Problem summary
- Root cause chain
- Key evidence (log lines, trace attributes)
- Affected component
- Recommended squad
- Related work items

This lets the user review, correct, or refine the analysis before it goes to ADO.

### Interactive mode (default): Ask before posting

**In interactive mode, after presenting findings, explicitly ask:**
> "Shall I post this analysis to ADO and tag {squad}?"

**Do NOT post or tag until the user confirms.** This is the default behavior — `--auto` must be explicitly specified to skip confirmation.

### Compose and Post via Subagent

**Only after user confirms (interactive) or immediately (--auto).** Spawn a subagent (lightweight model) to:

1. Read `references/comment_template.md` — HTML template, Grafana deep link construction, section guidelines
2. Receive the structured findings summary from main context (the sections above, as plain text)
3. Compose the full HTML comment using the template, adapting sections to available data
4. Post to ADO as an HTML comment using `wit_add_work_item_comment` (format: html)

This keeps the HTML template out of the main context window (progressive disclosure) and avoids compaction risk at the synthesis stage.

**Subagent prompt pattern:**

> Read `references/comment_template.md` for the HTML template and formatting guidelines.
> Compose an HTML triage comment for ADO work item #{id} using these findings:
> {paste the structured findings summary here}
> Post the comment using `wit_add_work_item_comment` with format=html.
> Return: confirmation that comment was posted, or the composed HTML if posting fails.

## Phase 7: Tag Squads

**Read `references/squad_registry.md`** for the squad table, selection rules, and component-to-squad mapping.

1. **Select squad(s)** — based on area path, keywords, affected component. Limit to 1-2.
2. **Interactive mode**: Present squad recommendation as part of Phase 6 findings. Wait for user confirmation before updating.
3. **`--auto` mode**: Update immediately after posting comment.
4. **Update work item** — set `Custom.IdentifiedSquad` field.
5. **Post tagging comment** — explain the routing decision.

**Squad routing risk — wrong root cause = wrong team.** The squad recommendation is only as good as the root cause analysis. If the analysis was Slack-driven or skipped telemetry, the squad tag may route to the wrong team, wasting engineering time. For example, a ticket titled "cannot go to BEC" might be tagged to BEC/Mechatronics, but if telemetry shows the BECs are healthy and the real issue is path planning on a different floor, the correct squad is Navigation/Fleet. **Always derive squad from the telemetry-verified root cause, not from the ticket title or Slack discussion.**

<!-- Phase Flow Summary, Decision Matrix, and Error Recovery removed — covered by the phase sections above and the HARD RULE: Stop and Ask on Failure section. -->
