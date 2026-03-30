# Tempo Trace Analysis Playbook

> **STATUS: PLACEHOLDER** — Tempo tools are available but returned no spans for the 96902 investigation window. Needs a ticket with active trace data to populate.

## What This Will Cover (Phase 4, Steps 7-10)

Once we hit a ticket with Tempo trace data, this file will be populated with:

- **Attribute discovery** — `tempo_get-attribute-names` to map available span attributes per service
- **TraceQL search patterns** — effective queries for error spans, slow requests, service-to-service traces
- **Trace correlation** — linking Loki log timestamps (±2 min) to Tempo trace IDs
- **Span aggregation** — counting spans by service, operation, status to find anomalies
- **Full trace retrieval** — `tempo_get-trace` for deep dive on specific trace IDs

## Known MCP Tools Available

| Tool | Purpose |
|---|---|
| `tempo_get-attribute-names` | List available span attributes |
| `tempo_get-attribute-values` | Values for a specific attribute |
| `tempo_traceql-search` | Search spans with TraceQL |
| `tempo_get-trace` | Full trace by ID |
| `tempo_traceql-metrics-instant` | Instant metrics from TraceQL |
| `tempo_traceql-metrics-range` | Range metrics from TraceQL |
| `tempo_docs-traceql` | TraceQL syntax reference |

## What We Know So Far

- Tempo datasource exists on `dashboards-warehouse.ep-r.io`
- Sootballs edge services (gbc, gwm, ims) may emit traces — unconfirmed
- Robot-side apps do NOT emit traces (local ROS, no OpenTelemetry)
- Ticket 96902 had zero matching spans in the incident window

## Pending Update Trigger

When an investigation finds active Tempo data:
1. Document the TraceQL patterns that returned results
2. Map which services/deployments emit traces
3. Document correlation workflow between Loki timestamps and Tempo spans
4. Replace this placeholder with live-tested content
5. Tag update with ticket ID

---

*Placeholder created from: Ticket 96902 investigation (Tempo steps returned empty)*
