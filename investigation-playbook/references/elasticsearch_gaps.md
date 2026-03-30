# Elasticsearch — Known Gaps

> **STATUS: PLACEHOLDER** — No MCP tool exists to query Elasticsearch datasources directly. This is a platform limitation, not a token issue.

## The Problem

Sootballs uses Elasticsearch for some Grafana dashboards (e.g., `battery-status-chart`, datasource UID `PFunyEb4k`). The Grafana MCP server has no `query_elasticsearch` tool — only Loki, Prometheus, and ClickHouse are supported.

## What Data Lives in Elasticsearch

| Dashboard | ES Datasource | Data Type |
|---|---|---|
| Battery Status Chart | `PFunyEb4k` | Battery level, charging state, dock events |
| *(discover more per investigation)* | | |

## Current Workarounds

1. **Dashboard panel query extraction** — `get_dashboard_panel_queries` can reveal the ES query structure from existing panels
2. **Deep links** — `generate_deeplink` to the dashboard for manual review
3. **Cross-reference from Loki** — if ES has battery data, Loki has GBC logs that reference the same charging events from the service side

## What Would Fix This

- Grafana MCP adds `query_elasticsearch` tool (feature request)
- Direct ES API access via a separate MCP server
- Export ES data to Loki (architecture change)

## Pending Update Trigger

If Grafana MCP adds ES support or an alternative query path is found:
1. Document the query patterns
2. Add ES to the Loki playbook as a companion data source
3. Replace this placeholder with live-tested content

---

*Placeholder created from: Ticket 96902 investigation (battery-status-chart dashboard uses ES)*
