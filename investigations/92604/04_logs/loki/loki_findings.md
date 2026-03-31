# Loki Evidence Summary — Ticket #92604

## Data Availability
- **Incident window:** 2026-01-29T23:02:00Z to 2026-01-29T23:22:00Z
- **Data status:** EXPIRED — Loki retention ~30 days, incident is 59 days old (current: 2026-03-30)
- **Confirmed labels:** site=htskob001, deployment_name=amr07, hostname=amr07
- **Exporter:** OTLP (robot logs forwarded to Loki)

## Recent Data Sample (Mar 29, for label verification)
- rosbag rotation errors, costmap_2d WARN (Map update loop missed desired rate)
- Labels: deployment_name=amr07, hostname=amr07, site=htskob001, exporter=OTLP

## Evidence Gap
- **ALL incident-window Loki data is unavailable** — zero entries for Jan 29-30 at htskob001
- Cannot verify: PGS null pointer errors, empty response logs, robot trace data at incident time
- Cannot verify: GBC task assignment patterns, PGS message generation logs

## Implication
- Must rely on: ADO ticket data, fix PRs (code trace), Slack thread, similar ticket analysis
- Code trace (PR #5859, #5853, #5817) becomes primary evidence source
