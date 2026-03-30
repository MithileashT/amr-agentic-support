# Sootballs Multi-Agent RCA System

**v0.2.0** — 15 agents · 10 phases · 3 halt gates · 4 MCP servers

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│  ADO INVESTIGATION                                          │
│                                                             │
│  Phase 1: Intake ──► Phase 2: Similarity ──► Phase 3: Time  │
│  [senior-support-lead]                                      │
│                                                             │
│  ══════════════ HALT GATE 1 ════════════════                │
│  No Slack until after Grafana                               │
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

## Agent Roster (15 agents, 5 layers)

### Coordination Layer

| Agent | Phase(s) | Role |
|-------|----------|------|
| `senior-support-lead` | 1-3, 5, 8-10 | Orchestrator: intake, dispatch, synthesis, reporting |
| `senior-support-review` | 8, 10 | Adversarial reviewer: challenges hypotheses, closure verification |
| `pipeline-debugger` | on-demand | Pipeline validator: halt gate compliance, dispatch correctness |

### Log Analysis Layer (Phase 4)

| Agent | Dispatch | Role |
|-------|----------|------|
| `log-system` | Always | Grafana Loki/Tempo 6-step workflow + Prometheus metrics |
| `log-rosbag` | If rosbags exist | Rosbag analysis: topics, frequencies, state transitions |
| `log-db` | If DB dumps exist | PostgreSQL analysis: task traces, constraint violations |

### Slack Analysis Layer (Phase 6)

| Agent | Domain | Role |
|-------|--------|------|
| `slack-robot` | Robot | Navigation, sensor, PGS, WiFi thread extraction |
| `slack-backend` | Backend | Task, inventory, API, database thread extraction |
| `slack-ops` | Fleet/Infra | Deployment, edge, site operations thread extraction |

All Slack agents compare findings against locked log findings (aligns/contradicts/new_info).

### Code Trace Layer (Phase 7)

| Agent | Domain | Repos |
|-------|--------|-------|
| `github-robot` | Robot | rr_sootballs, rr_localization, rr_io_amr |
| `github-backend` | Backend | sootballs_wms_interface, sootballs_tasks, sootballs_ims, rr_gbc |
| `github-frontend` | Frontend | rr_amr_ui, rr_sootballs_robot_ui |

All code tracers use deployed tag (SW version binding), never main/latest.

### Product Manager Layer (Phase 9)

| Agent | Domain | Impact Focus |
|-------|--------|-------------|
| `pm-robot` | Robot | Picker throughput, AMR availability |
| `pm-wms` | Backend | Order fulfillment, data integrity |
| `pm-fleet` | Fleet/Infra | Site uptime, cross-site scope |

All PMs score: Severity × Reach × Frequency → P1-P4 with SLA deadlines.

## Domain Routing

| Domain | Log | Slack | Code | PM |
|--------|-----|-------|------|----|
| robot | log-system, log-rosbag | slack-robot | github-robot | pm-robot |
| backend | log-system, log-db | slack-backend | github-backend | pm-wms |
| fleet | log-system | slack-ops | — | pm-fleet |
| frontend | log-system | slack-ops | github-frontend | pm-fleet |
| mixed | all | all | all | all |

## Halt Gates

| Gate | After | Before | Constraint |
|------|-------|--------|------------|
| **Gate 1** | Phase 3 (Timeline) | Phase 4 (Logs) | No Slack agents until Phase 5 completes |
| **Gate 2** | Phase 5 (Log Lock) | Phase 6 (Slack) | Locked findings cannot be modified |
| **Gate 3** | Phase 7 (Code) | Phase 10 (Post) | ≥3 evidence categories required |

## Hard Rules

1. **Grafana before Slack** — independent telemetry first
2. **Site filter on edge** — ALWAYS `site=` on edge01-04 (shared devices)
3. **Full LOG_REGEX** — never a subset for spike detection
4. **Evidence before posting** — ≥3 categories or escalate
5. **Human comments = context** — never findings
6. **conversations.replies only** — never conversations.history
7. **SW version binding** — deployed tag, never main
8. **Verify fix via PR** — never claim "fix deployed" from version alone

## Escalation Modes

| Mode | Scope | When |
|------|-------|------|
| Scout | MCP-only (ADO + Grafana + Slack + GitHub) | Default |
| Scan | + download artifacts (rosbags, DB dumps) | Loki insufficient |
| Deep | + code repo checkout + file:line search | No code path found |

## MCP Server Configuration

`.vscode/mcp.json`:

```json
{
  "servers": {
    "slack":         { "command": "sh", "args": ["-c", "source .env && npx -y mcp-server-slack"] },
    "grafana":       { "command": "sh", "args": ["-c", "source .env && uvx mcp-grafana"] },
    "github":        { "command": "sh", "args": ["-c", "source .env && npx -y @modelcontextprotocol/server-github"] },
    "azure-devops":  { "command": "sh", "args": ["-c", "source .env && npx -y @azure-devops/mcp \"$ADO_ORG\" --authentication env"] }
  }
}
```

### Required `.env` Variables

| Variable | Server | Purpose |
|----------|--------|---------|
| `SLACK_BOT_TOKEN` | slack | Bot OAuth token (xoxb-) |
| `SLACK_TEAM_ID` | slack | Workspace ID |
| `GRAFANA_URL` | grafana | dashboards-warehouse.ep-r.io |
| `GRAFANA_SERVICE_ACCOUNT_TOKEN` | grafana | Service account token |
| `GITHUB_PERSONAL_ACCESS_TOKEN` | github | PAT with repo scope |
| `ADO_ORG` | azure-devops | rapyuta-robotics |
| `ADO_PAT` | azure-devops | Personal access token |
| `ADO_PROJECT` | azure-devops | sootballs-rops |

**Security**: `.env` is in `.gitignore`. Never commit tokens.

## File Locations

| File | Location | Purpose |
|------|----------|---------|
| Agent definitions | `.github/copilot/agents/*.agent.md` | 15 agent behavior specs |
| Pipeline config | `agents/pipeline.yaml` | Phase definitions, routing, gates |
| This README | `agents/README.md` | System documentation |
| **Investigations** | `investigations/<ticket_id>/` | Per-ticket investigation data archive |
| Scaffold script | `investigations/new_investigation.sh` | Creates new investigation folder |
| ADO skill | `ado-issue-analyzer/SKILL.md` | Detailed investigation procedures |
| Issue skill | `issue-analyzer/SKILL.md` | Orchestrator skill |
| RCA template + rubrics | `issue-analyzer/references/rca_template.md` | Phase 10 format, naming, rubrics |
| Handoff schemas | `agents/references/handoff_schemas.yaml` | Inter-phase artifact YAML schemas |
| Comment template | `agents/references/comment_template.md` | HTML template for ADO RCA posts |
| Convergence checklist | `agents/references/convergence_checklist.md` | Phase 8 hypothesis validation |
| Reference scripts | `ado-issue-analyzer/references/` | Utility scripts (download, DB, etc.) |
| Rosbag scripts | `rosbag-rca/scripts/` | Bag analysis scripts |
