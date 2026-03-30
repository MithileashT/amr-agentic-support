---
name: investigation-playbook
description: "Use when executing an ADO ticket investigation hands-on — guides Grafana/Loki query sequences, tool workaround patterns, evidence scaffolding, and hypothesis building. Practical companion to issue-analyzer pipeline."
---

# Investigation Playbook — v0.1.0

Hands-on execution guide for investigating Sootballs ADO tickets through MCP tools. While `issue-analyzer` defines the 10-phase pipeline architecture, this skill captures the **practical patterns** learned from live investigations — what actually works, what breaks, and how to work around it.

## When to Use

- Executing any phase of the investigation pipeline
- Querying Grafana/Loki/Tempo and hitting tool limitations
- Building evidence folder structure for a new ticket
- Formulating hypotheses from partial evidence

**REQUIRED BACKGROUND:** You MUST understand `issue-analyzer` for pipeline phases and `ado-issue-analyzer` for ADO procedures.

## Quick Reference

| Need | Reference | Status |
|------|-----------|--------|
| Loki query sequence | `references/loki_playbook.md` | LIVE |
| Tool quirks + workarounds | `references/grafana_workarounds.md` | LIVE |
| Evidence YAML templates | `references/evidence_templates.md` | LIVE |
| Slack thread extraction | `references/slack_playbook.md` | PLACEHOLDER — awaiting user token |
| GitHub code trace | `references/github_playbook.md` | PLACEHOLDER — awaiting repo-scoped PAT |
| Tempo trace analysis | `references/tempo_playbook.md` | PLACEHOLDER — awaiting working trace data |
| Elasticsearch queries | `references/elasticsearch_gaps.md` | PLACEHOLDER — no MCP query tool exists |
| Pipeline phases | `issue-analyzer/SKILL.md` | LIVE |
| ADO procedures | `ado-issue-analyzer/SKILL.md` | LIVE |

---

## 1. Folder Scaffolding

Create the investigation directory tree **before** starting Phase 1. Every artifact gets a home.

```
investigations/<ticket_id>/
├── ticket/              # Phase 1: ticket_packet.yaml
├── similar_tickets/     # Phase 2: similar_tickets.yaml
├── timeline/            # Phase 3: time_window.yaml
├── logs/
│   ├── loki/            # Phase 4: loki_findings.yaml
│   ├── tempo/           # Phase 4: tempo_findings.yaml
│   ├── rosbag/          # Phase 4: rosbag_findings.yaml (if applicable)
│   └── db/              # Phase 4: db_findings.yaml (if applicable)
├── locked_findings/     # Phase 5: locked_log_findings.yaml
├── slack/               # Phase 6: slack_summary.yaml
├── code_trace/          # Phase 7: trace_chain.yaml
├── hypothesis/          # Phase 8: hypothesis.yaml
├── impact/              # Phase 9: impact_assessment.yaml
└── rca_report/          # Phase 10: rca_report.md + rca_comment.html
```

## 2. Grafana Investigation Workflow

### Discover Data Architecture First

Before querying, map what exists:

1. **List datasources** → `list_datasources` — identify Loki, Prometheus, Elasticsearch UIDs
2. **Search dashboards** → `search_dashboards` with site name — find pre-built views
3. **Get dashboard queries** → `get_dashboard_panel_queries` — extract working LogQL/PromQL from existing panels

**Critical:** Sootballs uses shared edge infrastructure. Always filter by `site=<site_code>` (e.g., `site=skourw001`). Without this, you'll get data from ALL sites.

### Loki 6-Step Workflow

**Read `references/loki_playbook.md` for detailed query patterns.**

```
Step 1: Data inventory     — query_loki_stats per deployment (volumetric)
Step 2: Pattern discovery   — query_loki_patterns for template mining
Step 3: Targeted fetch      — query_loki_logs with specific filters
Step 4: Error extraction    — filter for error/warning/critical
Step 5: Deep links          — generate_deeplink for manual verification
Step 6: Baseline comparison — same queries against 24h-prior window
```

**Key insight:** Both `query_loki_stats` and `query_loki_logs` honor time ranges (`startRfc3339`/`endRfc3339`). See `references/grafana_workarounds.md` for full tool reference.

### When Loki Is Insufficient

Robot log availability in Loki **varies by site**. Always discover available deployments with `list_loki_label_values` (labelName=`deployment_name`).

| Site | In Loki | NOT in Loki |
|------|---------|-------------|
| skourw001 (SENKO Urawa) | gbc, gwm, ims, auth-service, wlan-timeout-detector, rops-ui | amr01-amr41 app logs, robot etcd, otel-collector |
| isdsig001 (Ishida Shiga) | gbc, gwm, ims, auth-service, **amr01-amr41** | Robot etcd, otel-collector |

If the issue is robot-level (NAV, LBC, motor) and the site has no AMR logs in Loki, you'll only see the **edge service perspective** (GBC seeing robots disconnect, wlan-timeout detecting drops). You need rosbags or device downloads for the robot's own logs.

## 3. Evidence Collection Patterns

### What Makes Good Evidence

Each finding must have:

| Field | Purpose | Example |
|-------|---------|---------|
| `id` | Unique reference | `LF-001` |
| `source` | Datasource + query | `Loki yodxs7y4k, {deployment="wlan-timeout-detector"}` |
| `time_range` | Exact window queried | `2026-03-13T21:50:00Z to 2026-03-14T00:20:00Z` |
| `observation` | What the data shows | `1,047 timeout events in 90-min window` |
| `significance` | Why it matters | `Baseline is <10/day — this is 100x spike` |
| `deep_link` | URL for manual review | Grafana Explore link |

### Building the Timeline

Merge findings chronologically across ALL sources. The timeline is the backbone of the RCA.

```yaml
unified_timeline:
  - time: "22:20:00Z"
    event: "WiFi timeout spike detected"
    source: LF-001
    severity: warning
  - time: "22:25:00Z"
    event: "GBC reports 0 agents available"
    source: LF-002
    severity: critical
```

### Locking Findings (Phase 5)

After log analysis, findings are **immutable**. This prevents Slack opinions or code analysis from retroactively re-interpreting what the logs showed.

- Locked findings get a `locked: true` flag and SHA-256 hash
- Slack can VERIFY or ADD NEW findings — never OVERRIDE
- If Slack contradicts logs → trust logs, flag the conflict

## 4. Hypothesis Technique

### Convergence-First Approach

Don't start with a hypothesis. Start with a convergence checklist:

```
Source              │ Finding                    │ Status
────────────────────┼────────────────────────────┼────────
Loki logs           │ [what you found]           │ ✓/✗/N/A
Tempo traces        │ [what you found]           │ ✓/✗/N/A
Rosbag/DB           │ [what you found]           │ ✓/✗/N/A
Code analysis       │ [what you found]           │ ✓/✗/N/A
Slack thread        │ [what you found]           │ ✓/✗/N/A
Similar tickets     │ [what you found]           │ ✓/✗/N/A
```

Then ask: **What single root cause explains ALL converging findings?**

### Causal Chain

Build a numbered chain: Step → Event → Evidence Source. Each link must reference a specific finding ID.

### Adversarial Self-Check

Before accepting any hypothesis:
1. Does the evidence ACTUALLY support this, or just look like it?
2. What else could explain the same symptoms?
3. Is A→B proven, or did A and B just co-occur?
4. Would this hypothesis predict the baseline behavior too? (If yes, it's too broad)
5. What evidence would DISPROVE this? Can you find it?

### Confidence Scoring

| Level | Criteria |
|-------|----------|
| HIGH | ≥3 sources converge, causal chain complete, code path confirmed |
| MEDIUM | 2-3 sources converge, causal chain plausible, some gaps |
| LOW | Single source, circumstantial, multiple alternative explanations |

## 5. Investigation Anti-Patterns

| Anti-Pattern | Why It's Bad | Do Instead |
|---|---|---|
| Reading Slack before logs | Opinions bias your log interpretation | Halt Gate 1: logs first, Slack after Phase 5 |
| Querying without site filter | Gets data from ALL sites, not your target | Always `site=<code>` or `deployment=<name>` |
| ~~Assuming `query_loki_logs` time range works~~ | ~~RESOLVED:~~ time range DOES work (verified 97251) | Use `startRfc3339`/`endRfc3339` params directly |
| Trusting absence of data as evidence | Tool limitations ≠ nothing happened | Document what you COULDN'T query and why |
| Over-exploring before locking | Infinite log chasing with no convergence | Set a finding limit per source, lock at Phase 5 |
| Single-source hypothesis | One finding ≠ root cause | Require convergence from ≥2 independent sources |

## 6. Evolving This Skill

This playbook grows with each investigation. After completing a ticket:

1. **New tool quirk?** → Update `references/grafana_workarounds.md`
2. **New query pattern that worked?** → Update `references/loki_playbook.md`
3. **New evidence type?** → Update `references/evidence_templates.md`
4. **New anti-pattern discovered?** → Add to Section 5

Tag updates with the ticket ID that taught the lesson.
