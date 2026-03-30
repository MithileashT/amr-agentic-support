# OKS Deployment Config Guide

Reference for navigating the `rr_oks_deploy` repo to understand what configuration was active on a site when an issue occurred.

## Repo Structure

```
rr_oks_deploy/
├── sites/                  # Per-site config (the main lookup target)
│   ├── prod/               # Production warehouses
│   ├── stag/               # Staging/lab sites
│   └── sim/                # Simulation environments
├── templates/              # Component deployment manifests (Jinja2 YAML)
├── configs/                # Shared config files (uploaded to all sites)
└── justfile                # Deploy recipes (just deploy, just deploy-component)
```

## Per-Site Folder

```
sites/<env>/<site-name>/
├── values.source.yaml     # HUMAN-MAINTAINED — the source of truth
├── configs/               # Site-specific config files (override shared configs/)
│   ├── server/            # OKS server overrides
│   ├── robot/             # Robot param overrides
│   ├── wms/               # WMS settings (postgres DSN, AWS config)
│   ├── owm/               # OWM bootstrap (csvs, scripts)
│   ├── gwm/               # GWM config (robots.json, maps.json, errors.json)
│   ├── perception/        # ML model configs, TensorRT engines
│   ├── maps/              # Tiled map files (.tmx)
│   ├── bec/               # Battery exchange controller params
│   ├── guardian/           # Guardian config
│   ├── auth/              # OIDC/Auth0 client creds
│   └── cups/              # Printer config
└── proxy.yaml             # Cloud proxy config
```

## values.source.yaml — Key Sections

This is the **most important file** for understanding a site's setup.

### Versions
```yaml
deployment_version: 2.9.0-rc5    # Overall version tag
image_tags:                       # Per-component overrides (sparse — only what differs)
  rcs:
    server: 2.9.0-rc5
    gwm_bootstrap: 2.0.0-rc2
  wms:
    server: 4.16.4
  robot: 2.9.0-rc5
```

### Site Identity
```yaml
common:
  site: nxminamino001             # Site identifier used everywhere
  map: prod_minamino_v2.tmx       # Active map file
  no_robots: 25                   # Fleet size
  ros_domain_id: 10               # ROS2 domain isolation
  simulation: false               # true = sim site
```

### Feature Flags (most relevant for issue analysis)
```yaml
# Server-side features
server:
  enable_signal_tower: true
  managed_dropoff: true
  fleet_assignment_enabled: true
  enable_rosbag: true

# Robot features
robot:
  rosbag: true
  enable_perception_pipeline: true

# Station features
station:
  enable_skeleton_tracking: true
  theme: default

# Component enables
elevator:
  enable: true
datastores:
  postgres:
    enabled: true
  barman:
    enabled: true
```

### Hardware Inventory
```yaml
device:
  edge:
    name: edge01
    ip: 10.117.33.1
  robots:
    - {name: oksbot1, id: 1}
    - {name: oksbot2, id: 2, robot_version: "3.1"}  # Per-robot overrides
  stations:
    - {name: station1, id: 1, projector_left_ip: 10.117.33.129}
  elevators:
    - {name: elevator1, id: '1', x_loc: n4, y_loc: '0', floor: '0'}
  battery_exchange_controllers:
    - {name: bec1, id: n13_0_1, ip: 10.117.33.32}
```

### Network (ROS domain peers)
```yaml
common:
  ros_domain_peers:
    edge: [10.117.33.1, 10.117.33.2]
    robot: [10.117.34.1, ...]
    station: [10.117.33.65, ...]
    bec: [10.117.33.32, ...]
    elevator: [10.117.33.225, ...]
```

## Templates — How Env Vars Map to Config

Templates in `templates/<component>/<component>.yaml` use Jinja2 to reference `values.source.yaml`:

```yaml
# In template:
- name: SITE
  default: "{{ common.site }}"
- name: ENABLE_ROSBAG
  default: "{{ robot.rosbag | default('true') }}"
- name: OWM_URL
  default: "http://{{ device.edge.ip }}:8083"
```

To find what env var controls a behavior:
1. Look in `templates/<component>/<component>.yaml` → `environmentVars:`
2. Trace the `{{ ... }}` expression back to `values.source.yaml`

## Config File Overrides

Config files are uploaded to rapyuta.io as **parameter trees**. Templates declare which trees they mount:

```yaml
features:
  params:
    trees:
      - maps      # → /opt/rapyuta/configs/maps/
      - server    # → /opt/rapyuta/configs/server/
      - robot     # → /opt/rapyuta/configs/robot/
```

Files come from two sources (site-specific overrides win):
1. `configs/` (shared, all sites)
2. `sites/<env>/<site>/configs/` (site-specific overrides)

## Common Lookup Patterns

### "What version was running?"
→ `values.source.yaml` → `deployment_version` + `image_tags.*`

### "Was feature X enabled?"
→ `values.source.yaml` → `server.*`, `robot.*`, `station.*`, `elevator.*`

### "What robots existed and their config?"
→ `values.source.yaml` → `device.robots` (check per-robot overrides like `robot_version`, `enable_perception`)

### "What config file was mounted for component X?"
→ `sites/<env>/<site>/configs/<component>/` (site-specific)
→ `configs/<component>/` (shared defaults)

### "What template env vars does component X use?"
→ `templates/<component>/<component>.yaml` → `environmentVars:` + `envArgs:`

### "What databases were configured?"
→ `values.source.yaml` → `datastores.multiple_databases` (comma-separated list)

### "What is the edge server IP?"
→ `values.source.yaml` → `device.edge.ip`

## High-Impact RCS Config Parameters

When analyzing fleet/bin_keeper/bin_assigner issues, diff site config overrides against defaults. These parameters interact multiplicatively — the combination removes safety valves, not individual values.

**Steps:**
1. Read site config files (`configs/server/bin_keeper.yaml`, `bin_keeper_overrides.yaml`, `bin_assigner.yaml`)
2. Read defaults in rr_oks repo (`oks_bin_keeper/config/bin_keeper.yaml`)
3. Diff and reason about impact on the observed failure mode

**Common high-impact parameters (verify defaults against current codebase):**

| Parameter | Typical Default | Risk when changed |
|---|---|---|
| `baseline_storage_assignments_quota` | ~500 | Limits L2→L3 vacate throughput — too low causes VacateController to stall |
| `l2_size_min` | ~4 | Smaller L2 buffer = less room to absorb surges before saturation |
| `stn_tiles_max_queuing` | varies | At 1.0 (100%) = no back-pressure — bins flood station tiles |
| `strict_sortkey_ordering` | false | When true, DEFERRED bins monopolize tile reservations |
| `delay_higher_sort_key` | false | When true, compounds strict ordering pressure |

**Note:** Defaults may change across releases. Always verify against the actual default config file at the deployed version, not this table.

## Site Name Resolution

ADO tickets reference sites by various names. Map to folder name:
- Ticket says "minamino" / "nx-minamino" → `sites/prod/nx-minamino-001/`
- Ticket says "hirano" / "hirano 2f" → `sites/stag/hirano-2f/`
- Ticket says "nippan" → `sites/prod/nippan-nakano-001/`
- Use fuzzy match on the folder names in `sites/prod/` and `sites/stag/`
