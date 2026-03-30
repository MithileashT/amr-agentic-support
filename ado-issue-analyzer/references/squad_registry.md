# Squad Registry

ADO teams in the Oks project. Use this to route tickets in Phase 7.

## Teams

| Squad | ADO Area Path | Domain & Ownership | Signal Keywords |
|---|---|---|---|
| **Mechatronics** | `Oks\Mechatronics` | Robot hardware, firmware, motors, sensorbars, base controller, BEC, battery, CAN bus, IMU, drivetrain, elevator controller | robot, motor, sensorbar, BEC, battery, CAN, IMU, drivetrain, base controller, elevator, reflectance |
| **WMS** | `Oks\WMS` | Warehouse Management System — orders, ASN, inbound/outbound, inventory, containers, bins, audits | order, ASN, inbound, outbound, inventory, container, audit, replenishment, shipment, WMS |
| **rops** | `Oks\Rops` | Robot Operations, docker, gateway, configtree, rio cli, rio apply, deployment, manifest, logs, metrics, grafana | fleet, task, robot ops, scheduling, GWM, workflow, operation, assignment, robot state |
| **RCS** | `Oks\RCS` | Robot Control System — motion planning, path planning, traffic management, multi-robot coordination | motion planning, path, traffic, collision avoidance, multi-robot, RCS, route |
| **Web Team** | `Oks\Web` | System UI (rr_system_ui) — web dashboard, monitoring, visualization | UI, dashboard, web, frontend, system UI, SUI, display, screen, browser |
| **Web ASRS** | `Oks\Web` | ASRS-specific web features, OWM (Order World Model) | ASRS, automated storage, retrieval, OWM, order world model, tile, spot, node, edge |
| **BA Team** | `Oks\BA` | Business Application — Handy Terminal (rr_oks_business_application), mobile app | handy, terminal, mobile, scanner, business application, handy terminal, Flutter |
| **oks-perception** | `Oks\Perception` | Computer vision, scanning, barcode reading, perception pipeline (**NOTE: currently handled by Systems squad**) | perception, scan, camera, barcode, vision, OCR, label, image |
| **oks-qa** | `Oks\QA` | QA and testing | test, QA, regression, validation |
| **oks-support** | `Oks\Support` | L1/L2 support, triage, deployment support | support, triage, L1, L2 |
| **Oks-operations** | `Oks\Oks-operations` | Site operations, field engineering, deployment, customer-facing | deployment, site, field, operations, customer, FE team, go-live, UAT |
| **Systems** | `Oks\Systems` | DevOps, infrastructure, CI/CD, networking, deployment tooling, perception (currently), simulation | infrastructure, DevOps, CI, CD, pipeline, networking, k8s, docker, deploy, perception, scan, camera, barcode, vision, simulation, sim, gazebo |
| **Structure** | `Oks\Structure` | Physical structure, racking systems, mechanical design | structure, rack, shelf, frame, mechanical |
| **Product** | `Oks\Product` | Product management, requirements, roadmap | product, requirement, feature request, roadmap, spec |

## Selection Rules

Apply in order:

1. **Area path match**: If the ticket's `System.AreaPath` directly matches a squad's area path, that squad is always included.
2. **Keyword match**: Scan title, description, observed behavior, repro steps, and findings for signal keywords. Rank by hit count.
3. **Affected component match**:
   - `oks_robot_base_controller`, `oks_navigation_controller`, `oks_navigation_estimator`, `oks_alica`, BEC → **Mechatronics**
   - `rapyuta-wms` → **WMS**
   - `rapyuta-owm`, OWM → **Web ASRS**
   - `rr_system_ui` → **Web Team**
   - `rr_oks_business_application` → **BA Team**
   - `rr_oks` (deployment/infra), perception pipeline, simulation → **Systems**
4. **Limit to 1-2 squads**: Pick the single best. Add a second only if the issue clearly spans two domains.
5. **Never tag**: `Oks Tribe` (umbrella), `Veriserve` (external QA partner), `DevOps Fuction Testing - NOT REAL TEAM`.
6. **Unclear? Leave it at Larry**: If squad cannot be clearly determined, do NOT set `Custom.IdentifiedSquad`. Leave assigned to **Larry Ng** (larry.ng@rapyuta-robotics.com) for manual triage.
