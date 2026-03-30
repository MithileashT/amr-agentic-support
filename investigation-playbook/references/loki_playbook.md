# Loki Query Playbook

Effective query patterns for Sootballs Loki investigation, learned from live ticket analysis.

## Datasource Reference

| Environment | Loki UID | Label |
|---|---|---|
| Production (JP) | `yodxs7y4k` | sootballs-prod-logs-loki |
| Production (US) | `c022f58f-b3ba-4c49-8300-bdf9e7a405c6` | sootballs-prod-logs-loki-US-latest |
| Staging | `Y46O2dL4k` | sootballs-staging-logs-loki |
| ~~Loki~~ | ~~`d1372ed2-fca4-452e-a48d-ba4726c90d4c`~~ | ~~Deprecated~~ |
| ~~rio-loki~~ | ~~`e6483f34-e2ce-411e-a21d-99a3691c929b`~~ | ~~Deprecated~~ |

## Step 1: Data Inventory (query_loki_stats)

**Purpose:** Map which deployments have logs in the incident window. This is your first move — don't query blindly.

```
Tool: query_loki_stats
Param: logql (NOT query)
```

Query each deployment separately to build a volume map:

```logql
# Edge services (always present in Loki for Sootballs sites)
{deployment_name="gbc", site="<SITE>"}
{deployment_name="gwm", site="<SITE>"}
{deployment_name="ims", site="<SITE>"}
{deployment_name="auth-service", site="<SITE>"}
{deployment_name="wlan-timeout-detector", site="<SITE>"}
{deployment_name="rops-ui", site="<SITE>"}

# Robot deployments (varies by site — some sites forward AMR logs to Loki)
# Always check: list_loki_label_values with labelName="deployment_name" to discover available deployments
{deployment_name=~"amr.*", site="<SITE>"}
```

**Expected output:** Bytes + line count per stream. Zero lines = deployment doesn't log to central Loki.

Record the inventory as a table in findings:

```yaml
data_inventory:
  - deployment: gbc
    lines: 47
    bytes: 12450
    note: "Fleet charging controller"
  - deployment: amr01
    lines: 0
    bytes: 0
    note: "Robot logs are local-only, not in Loki"
```

## Step 2: Pattern Discovery (query_loki_patterns)

**Purpose:** Server-side log template mining. Reveals error patterns without reading every line.

```
Tool: query_loki_patterns
Param: logql (NOT query)
```

```logql
{deployment_name="gbc", site="<SITE>"}
```

Look for templates with high volume spikes vs baseline. Compare incident window count against a 24h-prior window.

## Step 3: Targeted Fetch (query_loki_logs)

`query_loki_logs` supports `startRfc3339` and `endRfc3339` parameters for historical queries. Use it for both live and past incidents.

```logql
{deployment_name="gbc", site="<SITE>"} |= "error"
{deployment_name="wlan-timeout-detector", site="<SITE>"} |= "timeout"
{deployment_name="auth-service", site="<SITE>"} |~ "fail|denied|expire"
```

## Step 4: Error Extraction

Filter for severity levels across edge services:

```logql
{deployment_name=~"gbc|gwm|ims|auth-service", site="<SITE>"} |~ "error|ERROR|critical|CRITICAL|panic|PANIC"
```

For structured JSON logs (common in Sootballs):
```logql
{deployment_name="gbc", site="<SITE>"} | json | level=~"error|fatal"
```

## Step 5: Deep Link Generation

**Purpose:** When MCP tools can't fetch historical data, generate Explore URLs for manual review.

```
Tool: generate_deeplink
Params:
  resourceType: "explore"
  datasourceUid: "<LOKI_UID>"
  query: '<logql_query>'
  timeRange:
    from: "<epoch_ms>"
    to: "<epoch_ms>"
```

Generate deep links for:
1. Each deployment with non-zero volume in the incident window
2. Error-filtered views of high-volume deployments
3. The full unfiltered view for the site

**Tip:** Include deep links in your findings YAML — they serve as reproducible evidence pointers.

## Step 6: Baseline Comparison

Query the same deployments against a 24h-prior window using `query_loki_stats`. This reveals whether the incident volume is anomalous or normal.

```yaml
baseline_comparison:
  deployment: wlan-timeout-detector
  incident_window:
    lines: 1047
    period: "90 min"
  baseline_window:
    lines: 8
    period: "90 min (24h prior)"
  anomaly_factor: "130x"
```

## Environment → Site Mapping

Each Sootballs Loki environment covers a different region. **Always pick the right datasource UID based on site.**

| Environment | UID | Sites | Count |
|---|---|---|---|
| Production JP | `yodxs7y4k` | isdsig001, skourw001, + 69 more | 71 |
| Production US | `c022f58f-b3ba-4c49-8300-bdf9e7a405c6` | denjef001, hyphan001, ikowod001, miselk001, ntuphp001, uniegt001 | 6 |
| Staging | `Y46O2dL4k` | rrkibsim11, rrkibstg3, rrmaadev, rrshasim3, rrshastg1, rrshitest | 6 |

**First step in any investigation:** Determine which environment the site belongs to. Use `list_loki_label_values` with `labelName="site"` on the suspected datasource to confirm.

> **⚠️ MCP Limitation:** `list_loki_label_values` has NO filter parameter — it returns ALL values across the entire datasource. For filtered discovery (hostnames at a specific site, deployments for a specific AMR), use `loki_discovery.py` instead. See `grafana_workarounds.md` Pattern 5.

## Site Code Reference

| Site Name | Code | Environment | Devices in Loki | Notes |
|---|---|---|---|---|
| SENKO Urawa | skourw001 | Prod JP | edge01-edge04 | Edge services only — no robot logs in Loki |
| Ishida Shiga | isdsig001 | Prod JP | edge01 + amr01-amr23 (23 AMRs, 24 total) | Robot AMR logs ARE in Loki. Use `loki_discovery.py --label hostname --site isdsig001` for accurate filtered count. |

*(Add more sites as investigations cover them)*

## Common LogQL Patterns

> **GBC robot ID note:** GBC uses numeric IDs, not AMR names. To find amr21's activity in GBC, search `|~ "agent 21"` or `|~ "21"`, not `|~ "amr21"`.

### WiFi/Network Issues
```logql
{deployment_name="wlan-timeout-detector", site="<SITE>"} |= "timeout"
{deployment_name="auth-service", site="<SITE>"} |~ "authenticat|token|expire"
```

### Charging Issues
```logql
{deployment_name="gbc", site="<SITE>"} |~ "charge|battery|dock"
{deployment_name="gbc", site="<SITE>"} |= "agent" |~ "LOST|OFFLINE|disconnect"
```

### Task/Mission Issues
```logql
{deployment_name="gwm", site="<SITE>"} |~ "task|mission|cancel|abort"
{deployment_name="ims", site="<SITE>"} |~ "inventory|pick|place"
```

### Navigation / Planner Issues
```logql
{deployment_name="<AMR>", site="<SITE>"} |~ "(?i)(planner|blocked_goal|BLOCKED|block_goal|nav_server)"
{deployment_name="<AMR>", site="<SITE>"} |~ "(?i)(recovery|costmap|obstacle|realsense|locali)"
```

### Deployment/Infrastructure
```logql
{deployment_name=~".+", site="<SITE>"} |~ "OOM|restart|crash|signal"
```

---

*Last updated from: Ticket 96902 (battery/charging, SENKO Urawa), Ticket 97251 (PLANNER_BLOCKED_GOAL, Ishida Shiga)*
