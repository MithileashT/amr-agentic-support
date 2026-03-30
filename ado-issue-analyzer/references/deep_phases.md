# Deep Mode Phases

## Deep Entry: Resolve Code Path (Deep only)

**Error Trail — run throughout all Deep phases.** See `references/scan_phases.md` — Error Trail section.
Every script execution must be logged to `attachments/<id>/ERRORS.md`.
If any step fails, surface it explicitly before posting — never proceed silently past a failure.

**Only when entering deep mode.** Prerequisites:

| What | Where | How to get |
|---|---|---|
| OKS repos | `$OKS_REF` (default: `~/dev/oks_ref`) | Clone missing repos, pull stale ones |

### Required Repos (verify ALL exist before proceeding)

```bash
  # Set PRODUCT_REF and REPOS based on active product profile
  # OKS (default):
  PRODUCT_REF=${OKS_REF:-~/dev/oks_ref}
  REPOS=(
    "rr_oks"
    "rapyuta-owm"
    "rr_oks_deploy"
    "rr_system_ui"
    "rapyuta-wms"
    "rr_oks_business_application"
  )

  # Sootballs/AMR: if sootballs profile is active, use these instead:
  # PRODUCT_REF=${SOOTBALLS_REF:-~/dev/sootballs_ref}
  # REPOS=("rr_sootballs" "rr_io_amr" "rr_amr_gwm" "sootballs_ims"
  #         "sootballs_tasks" "sootballs_sites" "rr_system_ui")

for repo in "${REPOS[@]}"; do
  if [ ! -d "$PRODUCT_REF/$repo" ]; then
    echo "MISSING: $repo — cloning..."
    git clone git@github.com:rapyuta-robotics/$repo.git "$PRODUCT_REF/$repo"
  fi
done
```

**After cloning, align to version** (see Deep Phase 1 below). `rr_oks_deploy` does NOT need version alignment — always use the latest (it tracks deployment state, not release versions).

**Site config sanity check**: Verify the site directory exists in rr_oks_deploy:
```bash
# OKS:       ls $OKS_REF/rr_oks_deploy/sites/prod/<site>/values.source.yaml
# Sootballs: ls $SOOTBALLS_REF/sootballs_sites/sites/<site>/master.yaml
```
If missing, the site may use a different environment (`stag`, `sim`) or name convention.

## Deep Clustering: Coordinate Parallel Agents (multi-ticket deep)

When running deep analysis on multiple tickets concurrently, use a shared state file to avoid conflicts and share findings.

### State file: `$OKS_REF/.triage_state.json`

```json
{
  "version_lock": {
    "rr_oks": "2.10.0-rc6",
    "rapyuta-owm": "v4.20.13",
    "locked_by": "agent_97207",
    "locked_at": "2026-03-17T12:00:00Z"
  },
  "fix_search_cache": {
    "reset_pick_destinations_on_bin_full": {
      "commits": ["335cc78", "8184f41", "304fae3"],
      "deployed": {"335cc78": true, "8184f41": false, "304fae3": false},
      "first_available": {"8184f41": "v4.21.0"},
      "searched_by": "agent_97213"
    }
  },
  "db_containers": {
    "97206": "oks_db_97206",
    "97213": "oks_db_97213"
  },
  "ticket_clusters": {
    "os_migration_slot": ["97206", "97207", "97219"],
    "owm_bin_full_clearing": ["97213", "97219"],
    "station_ui": ["97228"]
  }
}
```

### Coordination rules

| Resource | Constraint | Strategy |
|----------|-----------|----------|
| Git checkout version | All agents must use same tag | Lock in state file. First agent sets version, others read. If tickets need different versions, run sequentially. |
| Fix search results | Shared across related tickets | Cache in state file. Agent that searches first writes; others read and skip. |
| Docker DB containers | Port/name clash | Use ticket-specific container names (`oks_db_<ticket_id>`). Run on different ports. |
| Ticket clusters | Related tickets share code paths | Main context clusters tickets by component before dispatching. Agents in same cluster share findings via state file. |

### Clustering heuristic (main context decides before dispatching)

Group tickets that share:
1. **Same component** (e.g., `pick_operation_controller.cpp`) — read code once, apply to all
2. **Same site + version** — same git checkout, same deploy config
3. **Same error pattern** (e.g., all bin_full-related) — shared fix search

Run one deep agent per cluster, not per ticket. The agent analyzes all tickets in the cluster and writes findings to the shared state file.

**Example from Mar 17**: Tickets 97206/97207/97219 share OS migration logic + OWM bin_full. One deep agent analyzed all three using the same rr_oks and rapyuta-owm checkouts. Ticket 97228 (station UI) ran as a separate agent.

## Deep Phase 1: Align Repos to Version (Deep only)

Deep Phase 1 must complete before Deep Phase 2 — code search requires version-aligned repos.

Use per-component versions from `version.txt` (see Scan Phase 3 — Version Drift Detection). If no `version.txt` exists, fall back to `versions.env` from the rr_oks tag (`git show <tag>:versions.env`).

```bash
python3 references/set_versions.py --from-versions-txt attachments/<id>/versions.txt --oks-ref <path>
```

If Scan Phase 3 detected version drift, manually check out the deployed version for drifted components.

## Deep Phase 2: Search Code Across Repos (Deep only)

Uses **decide → execute → reason** pattern:

1. **Main context (big model)**: Based on all findings so far (errors, data anomalies, component), decides which repos to search and what to look for (error messages, function names, status transitions). If Phase 1 identified an implicated PR from ticket comments, examine that PR's diff first — only fall back to broad search if the implicated PR doesn't explain the findings.
2. **Subagent(s) (lightweight, one per repo)**: Searches the specified repo for the given patterns. Returns matching files, code snippets, function signatures.
3. **Main context**: Reads the code snippets, reasons about root cause, may dispatch follow-up search if initial results are inconclusive.

**Typical code locations**:
- **rapyuta-wms**: Django — `endpoints/`, `models/`, `serializers/`, `services/`
- **rapyuta-owm**: FastAPI, database-first architecture. Business logic lives in SQL functions in `ddls/functions/*.sql`, not Python. Python routes (`api/api_v1/`) are thin wrappers calling `func.owm.<function>()`. Always check `ddls/functions/` for operation lifecycle, status transitions, and validation logic.
- **rr_oks**: Docker configs, ROS packages (C++), Station Verification System (Python in `oks_station_verification_system/`)
- **rr_oks / oks_operation_scheduler**: C++ — owns operation creation decisions, compatibility rules (`operation_compatibility_checker.cpp`), duplicate prevention, and replan logic. **This is the decision-maker for all operation lifecycle questions.**
- **rr_system_ui**: React/Next.js — `src/`, `pages/`, `components/`
- **rr_oks_business_application**: Flutter/Dart

**Root cause attribution (HARD RULE)**: When the bug involves duplicate, conflicting, or unexpected operations:
1. **Start at the operation scheduler** — check the compatibility table (`operation_compatibility_checker.cpp`), the module's duplicate prevention logic (e.g., `audit_operation_controller.cpp` index checks), and the creation flow. The scheduler is the *decision-maker*; OWM is the *executor*.
2. **Distinguish root cause from defense-in-depth** — a missing DB constraint or a skipped lock is a *defense-in-depth gap*, not the root cause. The root cause is the component that made the wrong decision. Report both, but label them correctly: "Root cause: scheduler allows X. Defense-in-depth gap: OWM has no constraint preventing X."
3. **Respect intentional design** — when code explicitly skips something (e.g., bin locking for audits, `kind <> 'AUDIT'` in unlock checks), assume it's intentional for the single-operation case. The bug is the *combination* that the design didn't account for, not the individual skip. Don't flag intentional skips as bugs.
4. **Prioritize entry-point failures over downstream gaps** — when a flow fails at the first step due to a data/config mismatch (e.g., `requires_induction = false` → immediate 422), that is the **primary finding**. Downstream code gaps that were never reached should be labeled "theoretical gap, not triggered in this incident" — not presented as equal-severity bugs. Lead with the actual cause; mention theoretical gaps only as a secondary note.

**Tests as evidence**: When examining code, look for test cases that assert the buggy behavior. A test explicitly asserting the exact error from the bug report signals the behavior was intentional (by design) — the fix will require changing both the code AND the test. If no test covers the edge case, the bug is likely an unhandled scenario.

Hand off: **affected files, relevant code snippets, root cause hypothesis**.

## Deep Phase 3: Search for Existing Fixes (Deep only)

**After identifying the buggy code in Deep Phase 2**, check whether a fix already exists in the repo's git history. This often resolves the ticket immediately — the fix exists but hasn't been deployed.

### Steps

1. **Search git for fix commits** using the function name, error string, or ticket number:
   ```bash
   cd <repo>
   git log --all --oneline --grep="<function_name_or_error_pattern>"
   git log --all --oneline --grep="<related_ticket_number>"
   ```

1b. **Search GitHub PRs** (faster for cross-repo fixes and already-merged PRs):
   If Phase 1 identified an implicated PR, start there. Otherwise, use `mcp__github__search_pull_requests` with keywords from the error message, function name, or ticket number.

2. **If a fix commit is found**, verify whether it's in the deployed version:
   ```bash
   git merge-base --is-ancestor <fix_commit_hash> <deployed_tag>
   # Exit code 0 = fix IS in deployed version (possible regression)
   # Exit code 1 = fix is NOT in deployed version (known unfixed bug)
   ```

3. **Identify the first release containing the fix**:
   ```bash
   git tag --contains <fix_commit_hash> | sort -V | head -5
   ```

4. **Read the fix commit** to understand what it changes:
   ```bash
   git show --stat <fix_commit_hash>   # overview
   git show <fix_commit_hash>           # full diff
   ```

### Outcomes

| Result | Meaning | Action |
|---|---|---|
| Fix exists, NOT in deployed version | Known unfixed bug | Report: "Fix available in vX.Y.Z, deployed version is vA.B.C — upgrade needed" |
| Fix exists, IS in deployed version | Possible regression or different bug | Investigate further — the fix may be incomplete or the bug may have a different trigger |
| No fix found | New bug | Report root cause with file:line, suggest fix approach |

**Sibling fix side-effect check:** When a related ticket was "fixed" by a merged PR, don't just verify deployment — read the fix diff and check if it introduced a regression in the CURRENT ticket's scenario. Example: PR #10947 fixed shortage-after-shortage labels (#95132) but broke damage-after-damage labels (#95137) by changing the observer guard from `status == UNLOAD` to `status == ASSIGNED and complete`, which fails under `skip_label_verification_on_unload=true`. The sibling fix IS a suspect, not just a reference.

Hand off: **fix status** (commit hash, PR number, fix version, deployment status) + **root cause** from Deep Phase 2.
