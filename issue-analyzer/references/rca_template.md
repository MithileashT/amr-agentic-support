# RCA Report Template — Phase 10

## File Naming Convention

```
RCA-<TICKET>-<SITE_CODE>-<ROBOT_OR_COMPONENT>.md
```

| Token | Format | Examples |
|-------|--------|----------|
| `TICKET` | ADO work item ID | `96902`, `97251` |
| `SITE_CODE` | Deployment site code | `skourw001`, `isdsig001`, `stlnwt001` |
| `ROBOT_OR_COMPONENT` | Affected unit (lowercase) | `amr21`, `fleet`, `edge01`, `gbc`, `wms` |

Examples:
- `RCA-96902-skourw001-fleet_charging.md`
- `RCA-97251-isdsig001-amr21.md`
- `RCA-97294-stlnwt001-amr01.md`

Rules:
- Hyphens between tokens, underscores within tokens
- No error name in filename (keep inside the file)
- Lowercase everything except `RCA` prefix

## ADO Comment File

```
RCA-<TICKET>-ado_comment.html
```

Same RCA content rendered as HTML for posting into the ADO ticket discussion.

---

## Template

```markdown
---
ticket: <TICKET_ID>
site: <SITE_CODE>
robot: <ROBOT_OR_COMPONENT>
date: <INVESTIGATION_DATE>  # YYYY-MM-DD
incident_date: <INCIDENT_DATE>  # YYYY-MM-DD
mode: scout | scan | deep
path: R | D | U | F  # Robot / DB / UI / Fleet
confidence: HIGH | MEDIUM | LOW
priority: P1 | P2 | P3 | P4
squad: <PRIMARY_SQUAD>
pipeline_version: <VERSION>
---

# RCA — Ticket <ID>: <SHORT_ERROR_TITLE>

## 1. Incident Summary

| Field | Value |
|-------|-------|
| **Ticket** | [<ID>](https://dev.azure.com/rapyuta-robotics/sootballs-rops/_workitems/edit/<ID>) |
| **Incident Date** | <DATE> <TZ> |
| **Site** | <SITE_NAME> (<SITE_CODE>) |
| **Robot / Component** | <ROBOT_ID> (<GEN>, <VERSION>) |
| **SW Version** | <VERSION> |
| **Error** | <ERROR_CODE_OR_MESSAGE> |
| **Root Cause** | <ONE_SENTENCE_ROOT_CAUSE> |
| **Confidence** | <HIGH/MEDIUM/LOW> |
| **Priority** | <P1-P4> |
| **Recovery** | <HOW_IT_WAS_RECOVERED> |
| **Investigation Mode** | <scout/scan/deep> |

## 2. Hypotheses

| ID | Hypothesis | I | C | E | ICE | Status |
|----|-----------|---|---|---|-----|--------|
| H1 | <description> | ? | ? | ? | ? | ACCEPTED / ELIMINATED / OPEN |
| H2 | <description> | ? | ? | ? | ? | <status> |
| H3 | <description> | ? | ? | ? | ? | <status> |

> ICE: Impact (1-10) × Confidence (1-10) × Ease of validation (1-10)

## 3. Evidence

### 3.1 <SOURCE_1> (e.g., Loki — robot logs)

| Timestamp (UTC) | Event | Tag |
|-----------------|-------|-----|
| HH:MM:SS | <event> | [H1] |
| HH:MM:SS | <event> | [H2] |

### 3.2 <SOURCE_2> (e.g., Loki — GBC/edge)

| Timestamp (UTC) | Event | Tag |
|-----------------|-------|-----|
| HH:MM:SS | <event> | [H1] |

### 3.3 <SOURCE_3> (e.g., Source code / DB / Rosbag)

| Evidence | Tag |
|----------|-----|
| <finding> | [H1] |

### 3.4 Similar Tickets

| Ticket | Site | Robot | Date | Root Cause | Similarity |
|--------|------|-------|------|-----------|------------|
| <ID> | <site> | <robot> | <date> | <cause> | HIGH / MEDIUM / LOW |

## 4. Causal Chain

```
1. <TRIGGER_EVENT>
   └── Evidence: <source> [<tag>]
2. <NEXT_STEP>
   └── Evidence: <source> [<tag>]
3. ...
N. <FINAL_OUTCOME>
   └── Evidence: <source> [<tag>]
```

## 5. Five Whys

| # | Why? | Answer |
|---|------|--------|
| 1 | Why did <symptom> occur? | <answer> |
| 2 | Why did <answer_1> happen? | <answer> |
| 3 | Why did <answer_2> happen? | <answer> |
| 4 | Why did <answer_3> happen? | <answer> |
| 5 | Why did <answer_4> happen? | **<ROOT_CAUSE>** |

## 6. Fishbone Diagram

```
                         <INCIDENT_TITLE>
                                │
    ┌──────────────┬────────────┼────────────┬──────────────┐
    │              │            │            │              │
 Software     Controller    Sensors      Physics       Config
    │              │            │            │              │
 <factor>      <factor>     <factor>     <factor>     <factor>
```

> Adapt branch labels per path:
> - Path R: Software / Controller / Sensors / Physics / Config
> - Path D: Data / API / Backend / Config / External
> - Path U: Frontend / API / Data / Cache / Config
> - Path F: Fleet / Edge / Robot / Server / Config

## 7. Hypothesis Resolution

| ID | Hypothesis | Supporting | Contradicting | Absent | Verdict | Confidence |
|----|-----------|-----------|---------------|--------|---------|------------|
| H1 | <desc> | <evidence_refs> | <evidence_refs> | <missing_sources> | ACCEPTED | HIGH/MED/LOW |
| H2 | <desc> | <evidence_refs> | <evidence_refs> | <missing_sources> | ELIMINATED | LOW |

**Outcome:** <ROOT_CAUSE_CLASSIFICATION>
**Confidence:** <LEVEL> — <JUSTIFICATION>

## 8. Recommendations

### Immediate
- <what_was_done_or_needs_doing_now>

### Structural
- <code_or_process_change_to_prevent_recurrence>

### Monitoring
- <alert_or_dashboard_to_detect_early>

## 9. Evidence Gaps

| Gap | Impact on Confidence | Mitigation |
|-----|---------------------|------------|
| <missing_data_source> | <how_it_limits_analysis> | <workaround_used> |

## 10. RCA Quality Rubric

| # | Criterion | Result | Evidence |
|---|-----------|--------|----------|
| 1 | Data Grounding | PASS / PARTIAL / FAIL | <citation> |
| 2 | Code Traceability | PASS / PARTIAL / FAIL | <citation> |
| 3 | Depth of Reasoning | PASS / PARTIAL / FAIL | <N> causal chain steps |
| 4 | Completeness | PASS / PARTIAL / FAIL | <citation> |

> Rubric thresholds per path: see rubrics.md

## 11. Data Sources

| Source | Tool / Method | Entries / Result |
|--------|--------------|-----------------|
| Loki | mcp_grafana_query_loki_logs | <count> entries |
| ADO | mcp_azure-devops_wit_get_work_item | Ticket <ID> |
| GitHub | mcp_github_get_file_contents | <file:line> |

## 12. Pattern Match (if applicable)

| Ticket | Site | Robot | Root Cause | Classification |
|--------|------|-------|-----------|----------------|
| <prior_1> | <site> | <robot> | <cause> | <class> |
| **<current>** | **<site>** | **<robot>** | **<cause>** | **<class>** |

<structural_observation_if_pattern_exists>

---
*Generated by investigation pipeline v<VERSION> | Phases completed: <LIST> | Phases skipped: <LIST> (<REASON>)*
```

---

## Section Requirements by Path

| Section | Path R | Path D | Path U | Path F |
|---------|--------|--------|--------|--------|
| 1. Incident Summary | ✅ | ✅ | ✅ | ✅ |
| 2. Hypotheses | ✅ | ✅ | ✅ | ✅ |
| 3. Evidence | ✅ | ✅ | ✅ | ✅ |
| 4. Causal Chain | ✅ | ✅ | ✅ | ✅ |
| 5. Five Whys | ✅ | ✅ | ✅ | ✅ |
| 6. Fishbone | ✅ | optional | optional | ✅ |
| 7. Hypothesis Resolution | ✅ | ✅ | ✅ | ✅ |
| 8. Recommendations | ✅ | ✅ | ✅ | ✅ |
| 9. Evidence Gaps | ✅ | ✅ | ✅ | ✅ |
| 10. Rubric | ✅ | ✅ | ✅ | ✅ |
| 11. Data Sources | ✅ | ✅ | ✅ | ✅ |
| 12. Pattern Match | if recurrent | if recurrent | if recurrent | if recurrent |

## What Changed vs. Current Reports

| Improvement | Reason |
|------------|--------|
| YAML frontmatter | Machine-parseable metadata for registry, search, dashboards |
| Evidence Gaps section (§9) | Explicitly tracks what's missing — prevents false confidence |
| Fixed section order | Fishbone after 5 Whys (not at end), Rubric after Hypothesis Resolution |
| Consistent numbering | 12 sections max, same order every time |
| Similar Tickets inside Evidence (§3.4) | Not a standalone section — it's evidence like any other source |
| Footer with phase completion | Shows exactly which phases ran and which were skipped |
