# Evidence YAML Templates

Standard templates for investigation artifacts. Copy and adapt per ticket.

## ticket_packet.yaml (Phase 1)

```yaml
ticket_id: <ID>
title: "<title>"
fetched_at: "<ISO8601>"

metadata:
  area_path: "sootballs-rops\\<area>"
  state: "<Active|Resolved|Closed>"
  assigned_to: "<name>"
  created_date: "<ISO8601>"
  time_of_occurrence: "<ISO8601>"
  sw_version: "<tag>"

site:
  name: "<site_name>"
  code: "<site_code>"
  devices: ["<device1>", "<device2>"]

domain: robot | backend | fleet | frontend | mixed

description_parsed:
  problem: "<what happened>"
  affected_units: ["<robot/service list>"]
  error_pattern: "<key error string>"
  workaround: "<if any>"

context_sources:
  grafana_urls: []
  slack_urls: []
  pr_references: []

artifacts:
  attachments: []
  links_txt_params: {}
  versions_txt: {}
```

## time_window.yaml (Phase 3)

```yaml
ticket_id: <ID>
incident_time:
  utc: "<ISO8601>"
  epoch_s: <seconds>
  epoch_ms: <milliseconds>

investigation_window:
  start: "<ISO8601>"
  end: "<ISO8601>"
  start_epoch_ms: <ms>
  end_epoch_ms: <ms>
  margin: "±30min"
  rationale: "<why this margin>"

baseline_window:
  start: "<ISO8601 — 24h prior>"
  end: "<ISO8601 — 24h prior>"

target_entities:
  site: "<code>"
  robots: ["amr05", "amr09"]
  edge_devices: ["edge01"]
```

## loki_findings.yaml (Phase 4)

```yaml
ticket_id: <ID>
datasource:
  name: "<datasource_name>"
  uid: "<uid>"
  type: loki

data_inventory:
  - deployment: "<name>"
    lines: <count>
    bytes: <bytes>
    has_data: true|false
    note: "<context>"

findings:
  - id: "LF-001"
    source: "Loki <uid>, {deployment=\"<name>\", site=\"<site>\"}"
    time_range: "<start> to <end>"
    observation: "<what the data shows>"
    significance: "<why it matters, vs baseline>"
    deep_link: "<grafana_explore_url>"
    severity: info|warning|critical

tool_limitations:
  - tool: "<tool_name>"
    issue: "<what failed>"
    workaround: "<what you did instead>"
    impact: "<effect on investigation>"

deep_links:
  - label: "<description>"
    url: "<grafana_url>"

infrastructure_context:
  - "<key facts about data architecture>"
```

## locked_log_findings.yaml (Phase 5)

```yaml
ticket_id: <ID>
locked_at: "<ISO8601>"
lock_hash: "<sha256 of findings block>"

unified_timeline:
  - time: "<ISO8601>"
    event: "<what happened>"
    source: "<finding_id>"
    severity: info|warning|critical

immutable_findings:
  - id: "LF-001"
    locked: true
    source: "<data source>"
    observation: "<finding>"
    evidence_category: "grafana"

evidence_coverage:
  available:
    - category: grafana
      sources: ["Loki"]
      finding_count: <N>
  blocked:
    - category: "<name>"
      reason: "<why unavailable>"
      impact: "<what we're missing>"

halt_gate_2:
  passed: true|false
  rationale: "<why passing/failing>"
```

## hypothesis.yaml (Phase 8)

```yaml
ticket_id: <ID>
generated_at: "<ISO8601>"

hypotheses:
  - id: "Ha"
    label: "<short name>"
    statement: "<root cause statement>"
    status: ACCEPTED|ELIMINATED|UNDER_REVIEW
    confidence: HIGH|MEDIUM|LOW

    causal_chain:
      - step: 1
        event: "<what happened>"
        evidence: "<finding_id or source>"
      - step: 2
        event: "<consequence>"
        evidence: "<finding_id>"

    convergence:
      - source: "Loki logs"
        finding: "<what>"
        converges: true|false|null
      - source: "Slack thread"
        finding: "<what>"
        converges: true|false|null

    adversarial_review:
      confirmation_bias_check: "<assessment>"
      alternative_explanations: ["<alt1>", "<alt2>"]
      falsification_criteria: "<what would disprove this>"

    five_whys:
      - why: "<surface symptom>"
        because: "<immediate cause>"
      - why: "<immediate cause>"
        because: "<deeper cause>"

accepted_hypothesis: "Ha"
overall_confidence: HIGH|MEDIUM|LOW
confidence_rationale: "<why this level>"
```

## impact_assessment.yaml (Phase 9)

```yaml
ticket_id: <ID>

severity: "<description>"
reach: "<how many units/users affected>"
frequency: "<how often>"

priority: P1|P2|P3|P4
sla: "<response time>"

responsible_squads:
  primary:
    squad: "<name>"
    rationale: "<why>"
  secondary:
    squad: "<name>"
    rationale: "<why>"

recommendations:
  immediate: ["<action>"]
  short_term: ["<action>"]
  long_term: ["<action>"]
```

## code_trace.yaml (Phase 7)

```yaml
ticket_id: <ID>
phase: 7
agent: code-trace

code_trace:
  primary_file:
    repo: "<org/repo>"
    path: "<file_path>"
    branch: "<branch_or_tag>"

  error_code_origin:
    error: "<error name and code>"
    function: "<function_name>"
    trigger: |
      <code snippet or description of the trigger condition>
    key_insight: |
      <what this means for the investigation>

  recovery_behavior_flow:
    sequence:
      - "<step 1>"
      - "<step 2>"

  root_cause_candidates:
    primary:
      name: "<candidate name>"
      explanation: "<how it causes the error>"
      code_evidence: "<relevant code>"
      log_evidence: "<finding IDs>"

  similar_ticket_correlation:
    - ticket: <ID>
      cause: "<cause>"
      relevance: "<HIGH|MEDIUM|LOW — why>"
```

---

*Templates based on: Ticket 96902 investigation artifacts, Ticket 97251 (code trace)*
