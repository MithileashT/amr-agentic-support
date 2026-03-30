# GitHub Code Trace Playbook

> **STATUS: PLACEHOLDER** — Awaiting GitHub PAT with `repo` scope. Current PAT lacks access to private rapyuta-robotics repositories.

## What This Will Cover (Phase 7)

Once a repo-scoped PAT is provided, this file will be populated with:

- **Code search patterns** — `mcp_github_search_code` effective queries for error strings, function names, log message templates
- **Tag checkout workflow** — how to bind to deployed SW version (e.g., `3.5.2-rc2`) not main/latest
- **Fix PR discovery** — searching PRs that mention error patterns or function names from log findings
- **Deployment verification** — `git merge-base --is-ancestor <fix_hash> <deployed_tag>` to confirm if a fix was deployed
- **Repository mapping** — which repo to search per domain

## Repository → Domain Map

| Domain | Repositories |
|---|---|
| Robot | `rr_sootballs`, `rr_localization`, `rr_io_amr` |
| Backend | `sootballs_wms_interface`, `sootballs_tasks`, `sootballs_ims`, `rr_gbc` |
| Frontend | `rr_amr_ui`, `rr_sootballs_robot_ui` |

## Known MCP Tools Available

| Tool | Purpose |
|---|---|
| `mcp_github_search_code` | Search code across repos |
| `mcp_github_get_file_contents` | Read specific file at ref |
| `mcp_github_list_commits` | Commit history |
| `mcp_github_list_pull_requests` | PR search |
| `mcp_github_get_pull_request` | PR details |

## Token Requirements

| What | Current | Needed |
|---|---|---|
| GitHub PAT | No `repo` scope | `repo` scope for private rapyuta-robotics repos |
| Org access | Unknown | `rapyuta-robotics` org membership or SSO authorization |

## Pending Update Trigger

When user provides a GitHub PAT with repo scope:
1. Run Phase 7 on ticket 96902 — trace charging state machine in `rr_gbc` at tag `3.5.2-rc2`
2. Document actual search patterns, tool behaviors, and workarounds
3. Replace this placeholder with live-tested content
4. Tag update with ticket ID

---

*Placeholder created from: Ticket 96902 investigation (Phase 7 skipped)*
