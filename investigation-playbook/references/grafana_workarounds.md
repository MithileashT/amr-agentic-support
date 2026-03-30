# Grafana MCP Tool Workarounds

Known limitations and effective workarounds for Grafana MCP tools in the Sootballs investigation pipeline.

## Tool Limitation Matrix

| Tool | Limitation | Severity | Workaround |
|---|---|---|---|
| `query_loki_logs` | ~~Previously thought broken~~ — start/end time params WORK | **None — resolved** | Use `startRfc3339`/`endRfc3339` params directly |
| `query_loki_stats` | Only supports label matchers, NOT filter expressions (`\|~`, `\|=`) | Medium | Use broad label matchers, filter results client-side |
| `query_loki_patterns` | Param is `logql`, not `query` | Low | Use correct param name |
| `query_loki_stats` | Param is `logql`, not `query` | Low | Use correct param name |
| `query_prometheus` | Requires `startTime` (not `start`), `queryType` must be set | Low | Use correct param names |
| `list_prometheus_metric_names` | `regex` filter causes 500 on some datasources | Medium | Omit regex, filter results client-side |
| `list_loki_label_values` | **No filter/query parameter** — returns ALL values across entire datasource, ignoring site/hostname selectors | **HIGH** | Use `loki_discovery.py` (Pattern 5 below) |
| `get_panel_image` | Requires Grafana Image Renderer plugin (not installed) | High | Use `generate_deeplink` for manual screenshots |
| `find_error_pattern_logs` | Requires Sift plugin (not installed, returns 404) | High | Manual pattern analysis via `query_loki_patterns` |
| No ES query tool | Elasticsearch datasources can't be queried via MCP | **CRITICAL** | Use `get_dashboard_panel_queries` to extract ES queries, use deep links |
| Prometheus JP | `d48d3ec9-6300-4015-a7bf-c75a4bf0da82` returns HTTP 500 | High | Try alternative Prometheus datasources, or skip metrics |

## Effective Tool Usage Patterns

### Pattern 1: Direct Query + Deep Link (for historical data)

`query_loki_logs` with `startRfc3339`/`endRfc3339` is the primary approach for historical data. Supplement with deep links for manual verification.

```
1. query_loki_logs   → fetch logs directly with startRfc3339/endRfc3339 params
2. query_loki_stats  → confirms data volume in the time window (line count, byte volume)
3. generate_deeplink → creates Explore URL for manual verification and evidence
```

Use stats first to gauge volume, then fetch targeted logs. Deep links serve as reproducible evidence pointers.

### Pattern 2: Dashboard Mining (for unknown query patterns)

When you don't know what LogQL/PromQL to use:

```
1. search_dashboards → find dashboards mentioning the site/component
2. get_dashboard_panel_queries → extract working queries from panels
3. Adapt the queries with your time window and site filter
```

This is especially useful for Elasticsearch-backed panels — you can see the query structure even though you can't execute ES queries directly.

### Pattern 3: Datasource Discovery

Always start with `list_datasources` to map available data sources. Key Sootballs datasources:

| UID | Type | Name | Status |
|---|---|---|---|
| `yodxs7y4k` | Loki | sootballs-prod-logs-loki (JP) | Working |
| `c022f58f-b3ba-4c49-8300-bdf9e7a405c6` | Loki | sootballs-prod-logs-loki-US-latest | Working |
| `Y46O2dL4k` | Loki | sootballs-staging-logs-loki | Working |
| ~~`d1372ed2-...`~~ | ~~Loki~~ | ~~Loki (deprecated)~~ | Deprecated |
| ~~`e6483f34-...`~~ | ~~Loki~~ | ~~rio-loki (deprecated)~~ | Deprecated |
| `PFunyEb4k` | Elasticsearch | (battery-status-chart) | No MCP query tool |
| `d48d3ec9-...` | Prometheus | sootballs-metrics-cortex-jp | 500 errors |

### Pattern 4: Correct Parameter Names

MCP Grafana tools have inconsistent parameter naming. Quick reference:

| Tool | Time params | Query param |
|---|---|---|
| `query_loki_logs` | `startRfc3339`, `endRfc3339` (WORKS) | `logql` |
| `query_loki_stats` | `start`, `end` (WORKS) | `logql` |
| `query_loki_patterns` | `start`, `end` | `logql` |
| `query_prometheus` | `startTime`, `endTime` | `expr` |
| `generate_deeplink` | `timeRange.from`, `timeRange.to` | `query` |

## What to Do When a Tool Fails

```
Tool returns error?
├── Parameter name wrong → Check the matrix above
├── 404/not found → Plugin not installed (Sift, Image Renderer)
├── 500 error → Datasource issue, try alternative or skip
├── Empty results → 
│   ├── Check site filter (missing = wrong site data)
│   ├── Check time range (tool might ignore it)
│   └── Data genuinely absent → document as negative finding
└── Unexpected data → Verify you're querying the right datasource UID
```

### Pattern 5: Filtered Label Discovery (loki_discovery.py)

**Problem:** `list_loki_label_values` has no `query` parameter — it returns ALL label values from the entire datasource. For JP prod (71 sites, hundreds of AMRs), this means hostnames from every site get mixed together.

**Solution:** Use `loki_discovery.py` which calls the same Loki API endpoint but correctly passes the `query` parameter through Grafana's datasource proxy.

```bash
# List hostnames at a specific site (~100ms, index-only, zero log scanning)
python3 ado-issue-analyzer/references/loki_discovery.py --label hostname --site isdsig001

# List deployments for a specific AMR
python3 ado-issue-analyzer/references/loki_discovery.py --label deployment_name --site isdsig001 --hostname amr21

# List all sites in US prod
python3 ado-issue-analyzer/references/loki_discovery.py --label site --uid us

# JSON output for scripted use
python3 ado-issue-analyzer/references/loki_discovery.py --label hostname --site isdsig001 --json

# Wider lookback (default 24h)
python3 ado-issue-analyzer/references/loki_discovery.py --label hostname --site isdsig001 --hours 720
```

**When to use:** Only needed when the ADO ticket does NOT specify the AMR number/hostname (~20% of cases). When the ticket provides the AMR, skip discovery and go straight to MCP `query_loki_logs`.

**API comparison:**
| Approach | Endpoint | Filter | Speed | Reads logs? |
|---|---|---|---|---|
| MCP `list_loki_label_values` | `/label/{name}/values` | None (broken) | Fast but wrong | No |
| `loki_discovery.py` | `/label/{name}/values?query={...}` | Correct | ~100ms | No (index only) |
| MCP `query_loki_logs` metric query | `/query_range` | Correct | 5-15s | Yes (full scan) |

## Deep Link Generation Reference

```
generate_deeplink params:
  resourceType: "explore"           # REQUIRED, top-level
  datasourceUid: "<uid>"            # REQUIRED, top-level  
  query: "<logql_or_promql>"        # the actual query
  timeRange:
    from: "<epoch_ms_string>"       # e.g., "1741905600000"
    to: "<epoch_ms_string>"
```

Always include `dashboardUid` when linking to a specific dashboard panel:
```
  resourceType: "dashboard"
  dashboardUid: "<uid>"
```

---

*Last updated from: Ticket 96902 investigation — all quirks verified live*
