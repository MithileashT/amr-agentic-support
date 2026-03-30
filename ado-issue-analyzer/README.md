# ADO Issue Analyzer

Automated triage of OKS warehouse robot incidents. Reads an Azure DevOps ticket, queries Grafana logs and traces, cross-validates with similar tickets, synthesizes findings, and tags the responsible squad — all via MCP, no downloads in the default mode.

## Quick Start

```
# 1. Install the skill (if not already done)
~/.agent-ai/setup.sh

# 2. Use it (Claude Code, Copilot CLI, OpenCode, etc.)
> Analyze ADO ticket 96803
> Analyze ADO ticket 96803 --auto    # posts to ADO without asking
> Analyze ADO ticket 96803 --scan    # adds rosbag/DB/config analysis
> Analyze ADO ticket 96803 --deep    # adds code search with file:line
```

## Setup

### 1. MCP Servers

The skill needs MCP servers to talk to ADO and Grafana. Setup varies by platform.

#### Azure DevOps MCP (required)

Provides ticket read/write access.

**Claude Code** (`~/.claude.json`):
```json
{
  "mcpServers": {
    "azure-devops": {
      "command": "npx",
      "args": ["-y", "@azure-devops/mcp@latest", "rapyuta-robotics", "--authentication", "envvar"],
      "env": { "ADO_MCP_AUTH_TOKEN": "<your-pat>" }
    }
  }
}
```

**VS Code Copilot** (`.vscode/mcp.json`):
```json
{
  "servers": {
    "azure-devops": {
      "command": "npx",
      "args": ["-y", "@azure-devops/mcp@latest", "rapyuta-robotics", "--authentication", "envvar"],
      "env": { "ADO_MCP_AUTH_TOKEN": "<your-pat>" }
    }
  }
}
```

**OpenCode** (`opencode.json`):
```json
{
  "mcpServers": {
    "azure-devops": {
      "command": "npx",
      "args": ["-y", "@azure-devops/mcp@latest", "rapyuta-robotics", "--authentication", "envvar"],
      "env": { "ADO_MCP_AUTH_TOKEN": "<your-pat>" }
    }
  }
}
```

**Gemini CLI** (`~/.gemini/settings.json`):
```json
{
  "mcpServers": {
    "azure-devops": {
      "command": "npx",
      "args": ["-y", "@azure-devops/mcp@latest", "rapyuta-robotics", "--authentication", "envvar"],
      "env": { "ADO_MCP_AUTH_TOKEN": "<your-pat>" }
    }
  }
}
```

**Get a PAT:** Azure DevOps → User Settings → Personal Access Tokens → New Token with `Work Items: Read & Write` scope for the `rapyuta-robotics` org.

**Important:** Replace `<your-pat>` in the `ADO_MCP_AUTH_TOKEN` env var above. The `--authentication envvar` flag tells the MCP server to read the PAT from `ADO_MCP_AUTH_TOKEN` (this is different from `--authentication env` which uses Azure Identity SDK). For local scripts like `ado_download.py`, you can also save the PAT to `~/.ado_pat` for convenience.

#### Grafana MCP (recommended)

Provides Loki log queries and Tempo trace queries. Without it, scout mode can only read the ticket.

```json
{
  "grafana": {
    "command": "uvx",
    "args": ["mcp-grafana"],
    "env": {
      "GRAFANA_URL": "https://oks-dashboards.rapyuta.io",
      "GRAFANA_SERVICE_ACCOUNT_TOKEN": "<your-token>"
    }
  }
}
```

Add to the same config file as above (`mcpServers` / `servers` key depending on platform).

**Get a token:** Ask your Grafana admin for a service account token with Viewer role.

#### Slack MCP (optional)

Low-priority supplement — the skill works fine without it. Slack context is only checked when analysis is inconclusive.

**Claude Code:**
```bash
claude plugins install slack
```

**All other platforms** — add to your MCP config (`mcpServers` / `servers` key):
```json
{
  "slack": {
    "command": "npx",
    "args": ["-y", "@anthropic/slack-mcp@latest"],
    "env": {
      "SLACK_BOT_TOKEN": "xoxb-...",
      "SLACK_TEAM_ID": "T0JM5N0TE"
    }
  }
}
```

**Get a bot token:** Create a Slack app at api.slack.com/apps → OAuth & Permissions → add scopes `channels:history`, `channels:read`, `search:read`, `users:read` → Install to workspace → copy Bot User OAuth Token (`xoxb-...`). Team ID is in workspace URL or admin settings.

**Slack thread fallback**: If the MCP returns empty results for older threads,
`references/slack_thread_fetcher.py` reads the same token from `~/.slack_config.json`
automatically — no extra setup needed.

#### GitHub MCP (optional, helps with fix verification)

When the skill finds a "known issue match," it verifies whether the fix PR was actually merged. This requires GitHub API access.

```json
{
  "github": {
    "command": "npx",
    "args": ["-y", "@modelcontextprotocol/server-github"],
    "env": { "GITHUB_PERSONAL_ACCESS_TOKEN": "<your-token>" }
  }
}
```

### 2. Scan Mode Prerequisites (only if using `--scan`)

| What | Install | Purpose |
|------|---------|---------|
| `rosbags` | `pip install rosbags` | Parse ROS bag files (pure Python, no ROS needed) |
| Docker | `sudo usermod -aG docker $USER` | Load SQL dumps into Postgres for DB analysis |
| Rapyuta token | `rio auth login` | Download device files from gaapiserver |

### 3. Deep Mode Prerequisites (only if using `--deep`)

Clone OKS repos: `python3 references/clone_repos.py ~/oks_repos`

## How It Works

### Three Modes

| Mode | What it does | MCP calls only? |
|------|-------------|-----------------|
| **Scout** (default) | Read ticket → Loki logs → Tempo traces → similar tickets → synthesize + tag | Yes |
| **Scan** | Scout + download rosbags/DB dumps/configs for offline analysis | No — downloads files |
| **Deep** | Scan + search code repos for root cause with `file:line` references | No — reads local repos |

### Phase Flow (Scout)

```
Phase 1  → Read ADO ticket (relations, comments, metadata)
Phase 2  → Scope search space (time anchor, component routing)
Phase 3  → Query Loki logs (pattern mining, spike detection, duration chase)
Phase 4  → Query Tempo traces (robot state snapshots)
Phase 5  → Cross-validate with similar tickets + verify fix PR merge status
Phase 6  → Synthesize findings + post HTML comment to ADO
Phase 7  → Tag responsible squad
```

Scan adds: **Scan Phases 1-3** (DB analysis, rosbag analysis, site config)
Deep adds: **Deep Phases 1-3** (repo alignment, code search, existing fix search)

### Key Design Decisions

- **Loki first, always.** Loki logs are fast, always available, and provide the event narrative. Everything else (Tempo, DB, rosbags) is scoped by what Loki finds.
- **Independent analysis before pattern matching.** Similar ticket search runs in parallel but results are quarantined until Phase 5. This prevents false matches from biasing the investigation.
- **PR merge verification, not version arithmetic.** When a "known fix" is found, the skill checks GitHub to confirm the fix PR was actually merged to the release branch — version number comparison alone is unreliable.
- **Slack is supplementary.** The skill derives root cause from logs/traces/code, not from what people said in Slack. Slack context is only checked when analysis is inconclusive.

## File Structure

```
ado-issue-analyzer/
├── SKILL.md                          # Main skill (572 lines — scout workflow)
├── README.md                         # This file
└── references/
    ├── grafana_guide.md              # Loki/Tempo query patterns, gotchas
    ├── comment_template.md           # HTML template + formatting rules
    ├── squad_registry.md             # Squad routing table
    ├── scan_phases.md                # Scan-mode phases (DB, rosbag, config)
    ├── deep_phases.md                # Deep-mode phases (code search, fix search)
    ├── db_guide.md                   # Database tables and query patterns
    ├── rosbag_guide.md               # ROS bag topic tables and analysis
    ├── config_guide.md               # Site deployment config structure
    ├── platform_setup.md             # Per-platform MCP config details
    ├── ado_download.py               # Download ADO attachments
    ├── rapyuta_download.py           # Download from gaapiserver
    ├── prepare_artifacts.py          # Extract and classify downloaded files
    ├── config_lookup.py              # Look up site config from deploy repo
    ├── set_versions.py               # Align repos to a specific OKS version
    ├── load_db.py                    # Spin up Postgres with a SQL dump
    ├── load_snapshot.py              # Summarize postmortem JSON snapshots
    ├── analyze_csv.py                # Analyze test case CSV files
    └── clone_repos.py                # Clone all OKS repos
    └── slack_thread_fetcher.py       # Fetch Slack thread by URL when MCP history is insufficient
    └── save_evidence.py              # Save raw MCP responses to attachments/<id>/ for manual review
```

**Progressive disclosure:** SKILL.md (always loaded) contains only the scout workflow. Scan and deep phases live in reference files that are read on-demand when entering those modes. This keeps context costs low for the 80% of tickets that only need scout.

## Usage Examples

**Basic triage (most common):**
```
Analyze ADO ticket 96803
```
Reads the ticket, queries Loki + Tempo, finds root cause, presents findings, asks before posting.

**Batch triage (autonomous):**
```
Analyze ADO ticket 96803 --auto
```
Same as above but posts the comment and tags the squad without asking.

**Data-heavy investigation:**
```
Analyze ADO ticket 95692 --scan
```
Downloads rosbags and DB dumps from the ticket's attachments, runs offline analysis.

**Full root cause with code:**
```
Analyze ADO ticket 96279 --deep
```
Searches OKS code repos for the buggy code path, provides `file:line` references and fix suggestions.

## Improving the Skill

### Where to make changes

| What to change | Where |
|---------------|-------|
| Log search patterns | `SKILL.md` → `OKS_LOG_REGEX` (single canonical definition) |
| Comment formatting | `references/comment_template.md` → Formatting Rules section |
| Squad routing | `references/squad_registry.md` |
| Loki/Tempo query patterns | `references/grafana_guide.md` |
| Scan-mode workflow | `references/scan_phases.md` |
| Deep-mode workflow | `references/deep_phases.md` |
| New known error patterns | Add to `OKS_LOG_REGEX` in SKILL.md |
| Evidence persistence | `references/save_evidence.py` — called after every Loki/Tempo query |

### After making changes

```bash
# Sync to all platforms
~/.agent-ai/setup.sh --local --replace

# If updating the shared repo
cd ~/.agent-ai
git add skills/ado-issue-analyzer/
git commit -m "feat(ado-issue-analyzer): describe your change"
git push
```

### Feedback loop

The skill improves through field feedback. When an analysis is posted to ADO and reviewed:

1. **Check what the reviewer said** — did the analysis miss a log? Link wrong tickets? Break a Grafana link?
2. **Trace the gap** — was it a missing search term? A time window too narrow? A presentation issue?
3. **Fix the right file** — search patterns go in `OKS_LOG_REGEX`, formatting in `comment_template.md`, query logic in `grafana_guide.md`
4. **Run `setup.sh`** to sync

### Known limitations

- **Grafana links can break** if the dashboard UID or environment UUID changes. The skill validates links before posting and omits them if uncertain.
- **INFO-level logs are critical** for OKS robots (BEC visits, motor recovery, lifter state changes are all INFO). The canonical regex includes these but if a new INFO-level pattern appears, it needs to be added.
- **Fix version verification requires GitHub MCP.** Without it, the skill falls back to version number comparison which can be wrong (backport PRs may exist but not be merged).

## Supported Platforms

| Platform | Auto-discovers skill? | Subagent support? |
|----------|----------------------|-------------------|
| Claude Code | Yes | Yes |
| VS Code Copilot | Yes | Yes (agent mode) |
| Copilot CLI | Yes | Yes |
| OpenCode | Yes | Yes |
| Gemini CLI | No (symlink needed) | Limited |

### Gemini CLI Setup

```bash
mkdir -p ~/.gemini/skills/
ln -s ~/.claude/skills/ado-issue-analyzer ~/.gemini/skills/ado-issue-analyzer
```

Or add `@~/.claude/skills/ado-issue-analyzer/SKILL.md` to your project's `GEMINI.md`.
