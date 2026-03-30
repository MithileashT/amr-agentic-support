# The Complete Architecture — From Zero

> How skills, agents, folders, and MCP servers work together in this investigation repo.

---

## Part 1: The Two Fundamental Concepts

There are only **two things** in this system. Everything else is just folders and files.

### SKILL = A Book of Instructions

A skill is a **folder with a `SKILL.md` file**. That's it. It's a document that tells Copilot "when someone asks about X topic, read me first — I have the procedures, scripts, and knowledge."

**A skill cannot DO anything by itself.** It's a book. Books don't run. Someone has to read them and act.

### AGENT = A Worker Who Reads the Books

An agent is a **`.agent.md` file**. It gives Copilot a specific personality, specific tools, and specific rules. When Copilot loads an agent, it becomes that agent — it follows that agent's instructions.

**An agent can DO things** — query Grafana, post to ADO, read Slack, run scripts.

```
SKILL = Knowledge (what to do)
AGENT = Worker (who does it)
```

---

## Part 2: Who Calls Whom?

This is the key confusion. Here's the exact order:

```
Step 1:  YOU type "Analyze ticket 97294"
              │
Step 2:  COPILOT checks: "Does any SKILL match this message?"
              │
              │  It scans all skills registered in ~/.copilot/skills/
              │  Finds: issue-analyzer description says
              │  "End-to-end OKS issue analysis from just a ticket ID"
              │  MATCH!
              │
Step 3:  COPILOT reads issue-analyzer/SKILL.md
              │
              │  Now Copilot knows:
              │  "I need to run 10 phases, dispatch 15 agents,
              │   follow 3 halt gates"
              │
Step 4:  COPILOT becomes senior-support-lead agent
              │  (reads .github/copilot/agents/senior-support-lead.agent.md)
              │
Step 5:  COPILOT-as-senior-support-lead starts Phase 1
              │
              │  The SKILL.md says: "Phase 1 procedures are in
              │  ado-issue-analyzer/SKILL.md"
              │
              │  So the AGENT reads the ADO SKILL for instructions
              │
Step 6:  AGENT executes the procedures
              │  (runs preflight.py, fetches ticket from ADO via MCP)
              │
         ...continues through all 10 phases...
```

### The Answer: SKILLS DON'T CALL AGENTS. AGENTS DON'T CALL SKILLS.

**Copilot reads a SKILL to know THE PLAN.**
**Copilot loads an AGENT to become THE WORKER.**
**The WORKER reads other SKILLS to know HOW TO DO each step.**

Think of it as:

```
SKILL = Recipe book         (says "add salt, then stir")
AGENT = Chef wearing a hat  (the hat says "I'm the Grafana chef" or "I'm the Slack chef")
COPILOT = The person        (reads the recipe, puts on a hat, does the cooking)
```

---

## Part 3: Who Is Greater?

```
YOU (give the command)
  └── COPILOT (the brain — there's only ONE Copilot)
        └── reads SKILL (issue-analyzer) — the master plan
              └── becomes AGENT (senior-support-lead) — the lead worker
                    ├── reads SKILL (ado-issue-analyzer) — ADO procedures
                    ├── reads SKILL (rosbag-rca) — rosbag procedures
                    ├── reads SKILL (investigation-playbook) — tips & tricks
                    │
                    └── dispatches other AGENTS for specific phases
                          ├── log-system (reads ado-issue-analyzer for Grafana procedures)
                          ├── log-rosbag (reads rosbag-rca for bag procedures)
                          ├── slack-robot (knows how to search Slack)
                          ├── github-backend (knows how to search code)
                          └── ...etc
```

**Hierarchy:**

1. **YOU** — highest. You give the ticket.
2. **issue-analyzer SKILL** — master plan. Defines all 10 phases.
3. **senior-support-lead AGENT** — lead worker. Drives the pipeline.
4. **Other 3 SKILLs** — sub-manuals. Read by agents when needed.
5. **Other 14 AGENTs** — specialist workers. Called by the lead.

---

## Part 4: What's in the Repo vs What's in Copilot

```
YOUR REPO (/home/mithileash/Documents/investigation/)
├── issue-analyzer/          ← SKILL files (master plan)
├── ado-issue-analyzer/      ← SKILL files (ADO procedures)
├── rosbag-rca/              ← SKILL files (rosbag procedures)
├── investigation-playbook/  ← SKILL files (practical tips)
├── agents/                  ← pipeline.yaml + shared references
├── .github/copilot/agents/  ← 15 AGENT files (.agent.md)
├── investigations/          ← output folder (RCA reports, evidence)
└── scripts/                 ← utility scripts (lint_refs.py)

COPILOT'S GLOBAL FOLDER (~/.copilot/)
├── skills/
│    ├── issue-analyzer         → SYMLINK → repo/issue-analyzer
│    ├── ado-issue-analyzer     → SYMLINK → repo/ado-issue-analyzer
│    ├── rosbag-rca             → SYMLINK → repo/rosbag-rca
│    ├── investigation-playbook → SYMLINK → repo/investigation-playbook
│    ├── brainstorming/         ← YOUR OTHER SKILL (not in this repo)
│    ├── pdf/                   ← YOUR OTHER SKILL (not in this repo)
│    └── ...30+ other skills    ← NOT RELATED to this repo
│
└── agents/
     └── debugger.agent.md     ← GLOBAL VS Code agent (not in this repo)
```

**Key insight:** The 4 skill folders LIVE in the repo. Copilot finds them through symlinks. The 15 agent files ALSO live in the repo. Everything is in the repo.

---

## Part 5: Each Folder — What It Contains and Why

### `issue-analyzer/` — The Master Plan

```
issue-analyzer/
├── SKILL.md                          ← THE MAIN SKILL. Defines:
│                                        • 10 phases (what to do in order)
│                                        • 3 halt gates (when to stop and check)
│                                        • Domain routing (which agent for which domain)
│                                        • Escalation modes (scout/scan/deep)
│                                        • Which sub-skill to read in each phase
└── references/
    ├── rca_template.md               ← Template for final RCA report
    ├── investigation_registry.md     ← Log of completed investigations
    └── test_scenarios.md             ← Test cases for pipeline validation
```

**Analogy:** The project manager's playbook. "Step 1: do this. Step 4: send these agents. Step 8: review."

---

### `ado-issue-analyzer/` — The ADO/Grafana/DB Procedures Manual

```
ado-issue-analyzer/
├── SKILL.md                          ← Procedures for ADO work:
│                                        • How to fetch tickets
│                                        • How to query Grafana/Loki
│                                        • How to load DB dumps
│                                        • How to post RCA to ADO
│                                        • How to tag squads
└── references/
    ├── preflight.py                  ← Check auth is working
    ├── ado_download.py               ← Download ticket attachments
    ├── rapyuta_download.py           ← Download from Rapyuta
    ├── prepare_artifacts.py          ← Sort and classify downloads
    ├── load_db.py                    ← Spin up Postgres + load SQL dump
    ├── search_db_dump.py             ← Quick text search in SQL
    ├── clone_repos.py                ← Clone all OKS code repos
    ├── set_versions.py               ← Checkout the right code version
    ├── loki_discovery.py             ← Find Loki labels
    ├── squad_registry.md             ← Which squad owns what
    ├── db_guide.md                   ← How to query the DB
    └── rosbag_guide.md               ← Quick rosbag reference
```

**Analogy:** The operations manual. "Here's exactly how to download files, query logs, load databases."

---

### `rosbag-rca/` — The Rosbag Specialist Manual

```
rosbag-rca/
├── SKILL.md                          ← Core rosbag procedures:
│                                        • Phase 0: hypothesis formulation
│                                        • Known failure patterns
│                                        • How to use each script
├── scripts/
│   ├── bag_inspect.py                ← What's in the bag? (topics, duration)
│   ├── rosout_extract.py             ← Extract error/warn messages
│   ├── msg_inspect.py                ← Inspect specific message types
│   ├── frequency_check.py            ← Are messages at right frequency?
│   ├── timeline_extract.py           ← Build event timeline
│   ├── cross_correlate.py            ← Correlate across topics
│   └── state_transitions.py          ← Track state changes
├── phases/                           ← Step-by-step guides (loaded one at a time)
│   ├── steps1_orient.md              ← Step 1: inspect + extract
│   ├── step2_structure.md            ← Step 2: message structure
│   ├── step3_frequency.md            ← Step 3: frequency analysis
│   ├── step4_timeline.md             ← Step 4: timeline
│   ├── step5_cross_correlate.md      ← Step 5: cross-correlation
│   ├── step6_transitions_zoom.md     ← Step 6: state transitions
│   ├── step7_code_trace.md           ← Step 7: trace to source code
│   ├── step7b_hal_firmware.md        ← Step 7b: hardware layer
│   ├── step8_resolution.md           ← Step 8: resolve hypothesis
│   └── step9_report.md              ← Step 9: write report
└── references/
    ├── hypothesis_framework.md       ← How to formulate hypotheses
    ├── agentic_rca_architecture.md   ← Multi-agent design doc
    └── syntax_reference.md           ← Field path syntax
```

**Analogy:** The specialist consultant's toolkit. Only opened when there are `.bag` files to analyze.

---

### `investigation-playbook/` — The Tips & Tricks Notebook

```
investigation-playbook/
├── SKILL.md                          ← Practical guidance:
│                                        • Folder scaffolding
│                                        • Query sequences that work
│                                        • Tool workarounds
└── references/
    ├── loki_playbook.md              ← Loki query patterns
    ├── grafana_workarounds.md        ← Known Grafana tool bugs
    ├── evidence_templates.md         ← YAML templates for evidence
    ├── slack_playbook.md             ← Slack extraction patterns
    ├── github_playbook.md            ← Code search patterns
    ├── tempo_playbook.md             ← Trace analysis patterns
    └── elasticsearch_gaps.md         ← What doesn't work yet
```

**Analogy:** A senior engineer's personal notebook — "Grafana MCP has this bug, use this workaround."

---

### `agents/` — The Pipeline Configuration

```
agents/
├── pipeline.yaml                     ← THE REGISTRY of all 15 agents:
│                                        • Which agents exist + their roles
│                                        • Phase assignments
│                                        • Domain routing table
│                                        • Halt gate rules
│                                        • Memory configuration
├── README.md                         ← Documentation for the agent system
└── references/
    ├── comment_template.md           ← HTML template for ADO comments
    ├── convergence_checklist.md      ← Evidence convergence checker
    └── handoff_schemas.yaml          ← Data format between agents
```

**Analogy:** The company's org chart + rules of engagement.

---

### `.github/copilot/agents/` — The 15 Workers

```
.github/copilot/agents/
├── senior-support-lead.agent.md      ← THE BOSS worker
├── senior-support-review.agent.md    ← Adversarial reviewer
├── pipeline-debugger.agent.md        ← Pipeline fixer
├── log-system.agent.md               ← Grafana/Loki specialist
├── log-rosbag.agent.md               ← Rosbag specialist
├── log-db.agent.md                   ← Database specialist
├── slack-robot.agent.md              ← Robot Slack reader
├── slack-backend.agent.md            ← Backend Slack reader
├── slack-ops.agent.md                ← Ops Slack reader
├── github-robot.agent.md             ← Robot code searcher
├── github-backend.agent.md           ← Backend code searcher
├── github-frontend.agent.md          ← Frontend code searcher
├── pm-robot.agent.md                 ← Robot impact assessor
├── pm-wms.agent.md                   ← Backend impact assessor
└── pm-fleet.agent.md                 ← Fleet impact assessor
```

**Analogy:** 15 worker ID badges. Each badge says "your name is X, you can use tools Y, you work in phases Z."

---

## Part 6: How the Folders Communicate

Folders don't "talk" to each other. **Copilot reads from them in a specific order.** Here's the flow:

```
┌─────────────────────────────────────────────────────────────────────┐
│                                                                     │
│  1. COPILOT reads issue-analyzer/SKILL.md                          │
│     "I need to run 10 phases. Phase 1 uses ado-issue-analyzer."    │
│                                                                     │
│  2. COPILOT reads agents/pipeline.yaml                              │
│     "15 agents available. senior-support-lead runs Phase 1."       │
│                                                                     │
│  3. COPILOT reads .github/copilot/agents/senior-support-lead.agent.md│
│     "I am now senior-support-lead. I can use ADO + Grafana tools." │
│                                                                     │
│  4. COPILOT reads ado-issue-analyzer/SKILL.md                      │
│     "Phase 1 procedure: run preflight.py, then fetch ticket."      │
│                                                                     │
│  5. COPILOT runs ado-issue-analyzer/references/preflight.py         │
│     (actual execution — talks to ADO via MCP)                      │
│                                                                     │
│  6. For Phase 4, COPILOT reads .github/copilot/agents/log-system.agent.md│
│     "I am now log-system. I query Grafana."                        │
│                                                                     │
│  7. COPILOT reads investigation-playbook/SKILL.md                   │
│     "Workaround: use loki_discovery.py for label discovery."       │
│                                                                     │
│  8. If rosbags found, COPILOT reads rosbag-rca/SKILL.md            │
│     "Run bag_inspect.py, then frequency_check.py..."               │
│                                                                     │
│  ...and so on through all 10 phases...                              │
└─────────────────────────────────────────────────────────────────────┘
```

**It's one reader (Copilot) reading from multiple bookshelves (folders) in a planned order.**

---

## Part 7: Why Every Folder Has a SKILL.md

Because each folder IS a skill. But they have different **roles**:

```
issue-analyzer/SKILL.md         ← MASTER SKILL (the plan)
                                   "What to do, in what order"

ado-issue-analyzer/SKILL.md     ← SUB-SKILL (procedures)
rosbag-rca/SKILL.md             ← SUB-SKILL (procedures)
investigation-playbook/SKILL.md ← SUB-SKILL (tips)
                                   "How to do each step"
```

The master skill says **WHAT**. The sub-skills say **HOW**.

Each needs a `SKILL.md` because that's how Copilot discovers them. Without `SKILL.md`, the folder is just files — Copilot won't know to read it.

---

## Part 8: Skills vs Agents — Which Should Be More?

```
SKILLS = 4 (in this repo)   — one plan + three manuals
AGENTS = 15                 — one lead + 14 specialists
```

**This is correct.** You need few skills (the knowledge) but many agents (the workers). Just like a company has a few process documents but many employees.

If you had 15 skills and 4 agents, the agents would be overloaded — one agent trying to do Grafana + Slack + Code + DB. By having 15 agents, each one is focused:

| Agents | Skills they read |
|---|---|
| log-system | ado-issue-analyzer (Grafana queries), investigation-playbook (workarounds) |
| log-rosbag | rosbag-rca (bag analysis steps) |
| log-db | ado-issue-analyzer (DB procedures) |
| slack-* | issue-analyzer (what to look for in Slack) |
| github-* | ado-issue-analyzer (code search, version checkout) |
| pm-* | issue-analyzer (scoring criteria) |
| senior-support-lead | ALL skills (orchestrates everything) |
| senior-support-review | issue-analyzer (convergence checklist) |

---

## Part 9: The Complete Pipeline Flow

```
┌─────────────────────────────────────────────────────────────┐
│  Phase 1: Intake                                            │
│  Agent: senior-support-lead                                 │
│  Reads: ado-issue-analyzer (preflight, ticket fetch)        │
│  Output: ticket_packet.yaml                                 │
├─────────────────────────────────────────────────────────────┤
│  Phase 2: Similarity Search                                 │
│  Agent: senior-support-lead                                 │
│  Uses: Azure DevOps MCP                                     │
│  Output: similar_tickets.yaml (QUARANTINED until Phase 8)   │
├─────────────────────────────────────────────────────────────┤
│  Phase 3: Timeline Extraction                               │
│  Agent: senior-support-lead                                 │
│  Output: time_window.yaml                                   │
├═════════════════════════════════════════════════════════════╡
│  ═══ HALT GATE 1 ═══                                        │
│  "No Slack until after Grafana logs are locked"             │
├═════════════════════════════════════════════════════════════╡
│  Phase 4: Log Analysis (PARALLEL)                           │
│  ┌─────────────┬──────────────┬──────────────┐             │
│  │ log-system   │ log-rosbag   │ log-db       │             │
│  │ ALWAYS runs  │ IF bags      │ IF SQL dumps │             │
│  │ Grafana/Loki │ rosbag-rca   │ ado-issue-   │             │
│  │ + Tempo      │ scripts      │ analyzer DB  │             │
│  └─────────────┴──────────────┴──────────────┘             │
├─────────────────────────────────────────────────────────────┤
│  Phase 5: Log Finalization                                  │
│  Agent: senior-support-lead                                 │
│  Action: Merge findings → LOCK (immutable)                  │
│  Output: locked_log_findings.yaml                           │
├═════════════════════════════════════════════════════════════╡
│  ═══ HALT GATE 2 ═══                                        │
│  "Locked findings cannot be modified by Slack"              │
├═════════════════════════════════════════════════════════════╡
│  Phase 6 + 7 (PARALLEL)                                     │
│  ┌──────────────────┬──────────────────────┐               │
│  │ Phase 6: Slack    │ Phase 7: Code Trace  │               │
│  │ slack-robot       │ github-robot         │               │
│  │ slack-backend     │ github-backend       │               │
│  │ slack-ops         │ github-frontend      │               │
│  │ Verify vs locked  │ Find file:line       │               │
│  └──────────────────┴──────────────────────┘               │
├═════════════════════════════════════════════════════════════╡
│  ═══ HALT GATE 3 ═══                                        │
│  "≥3 evidence categories required before posting"           │
├═════════════════════════════════════════════════════════════╡
│  Phase 8: Hypothesis                                        │
│  senior-support-lead ↔ senior-support-review                │
│  (formulate ↔ challenge, max 2 rounds)                      │
├─────────────────────────────────────────────────────────────┤
│  Phase 9: Impact Assessment (PARALLEL)                      │
│  ┌──────────┬──────────┬──────────┐                        │
│  │ pm-robot  │ pm-wms   │ pm-fleet │                        │
│  │ Robot     │ Backend  │ Fleet    │                        │
│  │ impact    │ impact   │ impact   │                        │
│  └──────────┴──────────┴──────────┘                        │
├─────────────────────────────────────────────────────────────┤
│  Phase 10: Resolution                                       │
│  Agent: senior-support-lead (write RCA, post to ADO)        │
│  Review: senior-support-review (verify, no hallucinations)  │
│  Output: RCA-97294-stlnwt001-NAV.md                        │
└─────────────────────────────────────────────────────────────┘
```

---

## Part 10: The Final Complete Picture

```
╔══════════════════════════════════════════════════════════════════════════╗
║                        YOUR INVESTIGATION REPO                         ║
║                                                                        ║
║  ┌──────────────────────────────────────────────────────────────────┐  ║
║  │ SKILLS (Knowledge Layer — 4 folders with SKILL.md)              │  ║
║  │                                                                  │  ║
║  │  issue-analyzer/     = MASTER PLAN (10 phases, 3 gates)         │  ║
║  │  ado-issue-analyzer/ = ADO/Grafana/DB HOW-TO (10 scripts)      │  ║
║  │  rosbag-rca/         = ROSBAG HOW-TO (7 scripts, 10 phases)    │  ║
║  │  investigation-playbook/ = TIPS & WORKAROUNDS (7 playbooks)    │  ║
║  │                                                                  │  ║
║  │  Copilot finds these via symlinks:                               ║  ║
║  │  ~/.copilot/skills/issue-analyzer → repo/issue-analyzer          │  ║
║  │  ~/.copilot/skills/ado-issue-analyzer → repo/ado-issue-analyzer  │  ║
║  │  ~/.copilot/skills/rosbag-rca → repo/rosbag-rca                  │  ║
║  │  ~/.copilot/skills/investigation-playbook → repo/investigation-..│  ║
║  └───────────────────────────┬──────────────────────────────────────┘  ║
║                              │                                          ║
║                 Agents READ skills for instructions                     ║
║                              │                                          ║
║  ┌───────────────────────────▼──────────────────────────────────────┐  ║
║  │ AGENTS (Worker Layer — 15 files in .github/copilot/agents/)     │  ║
║  │                                                                  │  ║
║  │  COORDINATION:  senior-support-lead (drives everything)         │  ║
║  │                 senior-support-review (challenges findings)     │  ║
║  │                 pipeline-debugger (fixes pipeline issues)       │  ║
║  │                                                                  │  ║
║  │  LOG ANALYSIS:  log-system (Grafana), log-rosbag, log-db       │  ║
║  │  SLACK:         slack-robot, slack-backend, slack-ops           │  ║
║  │  CODE:          github-robot, github-backend, github-frontend  │  ║
║  │  IMPACT:        pm-robot, pm-wms, pm-fleet                     │  ║
║  │                                                                  │  ║
║  │  Registered in: agents/pipeline.yaml                            │  ║
║  │  Copilot finds these automatically (in .github/copilot/agents/) │  ║
║  └───────────────────────────┬──────────────────────────────────────┘  ║
║                              │                                          ║
║                 Agents USE MCP servers to talk to external tools         ║
║                              │                                          ║
║  ┌───────────────────────────▼──────────────────────────────────────┐  ║
║  │ MCP SERVERS (Tool Layer — .vscode/mcp.json)                      │  ║
║  │                                                                  │  ║
║  │  azure-devops → fetch tickets, post RCA, tag squads             │  ║
║  │  grafana      → query Loki logs, Tempo traces, Prometheus       │  ║
║  │  slack        → read Slack threads and messages                  │  ║
║  │  github       → search code, read files, check PRs              │  ║
║  │                                                                  │  ║
║  │  All need API tokens in .env file                                │  ║
║  └──────────────────────────────────────────────────────────────────┘  ║
║                                                                        ║
║  ┌──────────────────────────────────────────────────────────────────┐  ║
║  │ OUTPUT (investigations/ folder)                                  │  ║
║  │  investigations/97294/  ← evidence, logs, RCA reports            │  ║
║  │  investigations/96902/  ← evidence, logs, RCA reports            │  ║
║  └──────────────────────────────────────────────────────────────────┘  ║
╚══════════════════════════════════════════════════════════════════════════╝
```

---

## The One Rule to Remember

```
YOU → trigger SKILL → SKILL tells COPILOT the plan →
COPILOT becomes an AGENT → AGENT reads other SKILLS for procedures →
AGENT uses MCP SERVERS to do actual work → OUTPUT goes to investigations/
```

**Skills are books. Agents are workers. Copilot is the person who reads the books and wears the worker hats. MCP servers are the phones the workers use to call ADO/Grafana/Slack/GitHub.**

---

## Quick FAQ

**Q: Are skills calling agents?**
A: No. Copilot reads a skill, then loads an agent. The skill is a book, the agent is a hat Copilot puts on.

**Q: Are agents calling skills?**
A: Not exactly. When an agent needs procedures, Copilot (as that agent) reads the relevant skill file.

**Q: Which is greater — skills or agents?**
A: Skills define the plan (higher authority). Agents execute it (workers).

**Q: Why does every folder have SKILL.md?**
A: Because that's how Copilot discovers knowledge. No SKILL.md = invisible folder.

**Q: Should I have more skills or more agents?**
A: More agents. Few plans (4 skills), many workers (15 agents). Each agent is focused on one job.

**Q: What's in the `agents/` folder (not `.github/copilot/agents/`)?**
A: Configuration — pipeline.yaml (agent registry), templates, schemas. Not the agents themselves.

**Q: What's the `agents/pipeline.yaml` for?**
A: It's the org chart — lists all 15 agents, their roles, phases, tools, domain routing rules.

**Q: How do folders communicate?**
A: They don't talk to each other. Copilot reads from them in the order defined by issue-analyzer/SKILL.md.
