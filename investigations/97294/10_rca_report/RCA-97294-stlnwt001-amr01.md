# RCA Report — Ticket 97294

## BARCODE_TOPIC_CRITICAL on AMR01 at SBS Toshiba Logistics Niwatoko (stlnwt001)

**Investigation mode:** Deep (`--full`)
**Date:** 2026-03-29
**Ticket state:** Recovered
**Priority:** P3 (3 business days SLA)

---

## Problem Summary

AMR01 at SBS Toshiba Logistics Niwatoko (stlnwt001) displayed a persistent **BARCODE_TOPIC_CRITICAL** error starting 2026-03-18 at 10:46 JST. The barcode scanner could not reconnect to the robot PC, rendering the robot fully inoperable. A power cycle did not resolve the issue. Recovery was achieved by reverting the USB routing from an industrial USB-HUB back to a direct scanner cable connection.

## Root Cause

**Industrial USB-HUB is incompatible with the barcode scanner — scanner loses USB enumeration through the hub and cannot reconnect even after power cycling.**

The site had recently replaced the standard USB-HUB with an industrial USB-HUB on AMR01. After the replacement, the `rr_pa_amr_barcode_scanner` ROS node entered a continuous reconnection loop, publishing `Barcode Reader Disconnected, attempting reconnection` every 5 seconds. The BARCODE_TOPIC_CRITICAL error was raised and displayed on the robot's SUI screen.

The ticket notes `autosuspend: -1` as a possible contributing factor — Linux USB autosuspend may interact differently with an industrial USB-HUB, causing the hub to power-down the scanner port.

## Key Findings

| # | Time (JST) | Finding | Source |
|---|-----------|---------|--------|
| 1 | 10:44 | `rr_pa_amr_barcode_scanner` enters 5s reconnect loop (container 685784e) | Loki |
| 2 | 10:44 | Alica ErrorRecovery → GetErrorAction → WaitForJob state machine sequence | Loki |
| 3 | 10:45 | Power cycle performed (new container db0e379 starts) | Loki (monotonic TS) |
| 4 | 10:46 | Scanner STILL disconnected post-reboot — same 5s reconnect loop | Loki |
| 5 | 10:46 | Incident reported — BARCODE_TOPIC_CRITICAL on SUI | ADO ticket |
| 6 | 10:46+ | GBC: "Agent 1 Immobile" → "Agent 1 has multiple errors. No auto error action possible" | Loki (GBC/edge01) |
| 7 | 10:49+ | 5 SSH support sessions from 10.81.63.91 (user rr) for troubleshooting | Loki (journald) |
| 8 | Later | Recovery: routing changed from industrial USB-HUB back to direct scanner cable | ADO ticket |

## Error Volume

- **Barcode disconnect messages:** Continuous, every ~5 seconds from 10:44 JST until recovery
- **Estimated rate:** ~720 messages/hour
- **Baseline (24h prior, March 17):** 0 barcode disconnect messages from AMR01

## Related Tickets

| Ticket | Site | Robot | Date | State | Similarity |
|--------|------|-------|------|-------|------------|
| 94472 | cmlhmk001 | AMR01 | 2026-02-19 | Closed | **HIGH** — same HW (Gen3 v3), same `autosuspend: -1` mention |
| 95469 | ntussn001 | AMR06 | 2026-03-02 | Closed | HIGH — BARCODE_TOPIC_CRITICAL + black screen |
| 89981 | snkurw001 | AMR04 | 2025-12-27 | Closed | HIGH — recovery involved USB-HUB replacement |
| 89980 | cml-ibr | AMR19 | 2025-12-27 | Closed | MEDIUM — barcode topic + USB cable |
| 60004 | kkyfkk001 | AMR08/16 | 2025-04-17 | Closed | LOW — older incident |

**This is a recurring fleet-wide pattern.** The barcode scanner's USB connectivity is vulnerable to USB-HUB incompatibility and autosuspend settings.

## Affected Components

| Component | Status |
|-----------|--------|
| `rr_pa_amr_barcode_scanner` (ROS node) | Infinite 5s reconnect loop — no escalation |
| `auto_error_action` (GBC, edge01) | Cannot auto-recover with multiple errors |
| Industrial USB-HUB (hardware) | **Root cause** — incompatible with scanner |
| Linux USB autosuspend | **Contributing factor** — may power-down hub ports |

## Fix Status

- **Immediate recovery:** ✅ Reverted to direct scanner cable connection
- **Permanent fix:** ❌ No USB-HUB compatibility matrix exists
- **Software fix needed:** None identified — this is a hardware compatibility issue
- **Process fix needed:** USB-HUB replacement procedure should include scanner connectivity pre-check

## Recommended Actions

1. **Create USB-HUB compatibility matrix** for Gen3 v3 robots — document which industrial USB-HUBs are tested and approved
2. **Document `autosuspend=-1`** as a mandatory kernel parameter when using USB hubs on Sootballs robots
3. **Add scanner pre-check** to USB-HUB replacement SOP — verify barcode scanner connectivity before closing the hardware ticket
4. **Consider software improvement:** Add timeout/escalation in `rr_pa_amr_barcode_scanner` — after N failed reconnects, raise a clearer diagnostic instead of infinite retry

## Evidence Gaps

| Gap | Impact | Mitigation |
|-----|--------|------------|
| Slack thread not accessible (MCP not configured) | Cannot verify engineer observations | Ticket recovery field used instead |
| GitHub code search returns no results (private repos) | Cannot trace BARCODE_TOPIC_CRITICAL to file:line | Inferred from ROS node name + log patterns |
| No USB kernel dmesg logs in Loki | Cannot see USB enumeration failure at driver level | Journald only captures userspace logs for this site |

## Recommended Squad

**Hardware / Onsite Support** — This is a hardware compatibility issue, not a software bug.
