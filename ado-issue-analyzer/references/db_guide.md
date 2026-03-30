# DB Dump Analysis Guide

**Schemas change between releases.** Always discover the actual schema first. These are orientation hints, not a spec.

## Setup

```bash
# Load dump into Postgres container
python3 references/load_db.py <dump.sql>

# Query
docker exec ado-analyzer-pg psql -U postgres -d <database> -c "<SQL>"

# Tear down when done
python3 references/load_db.py --stop
```

Container: `ado-analyzer-pg`, port 15432, creds: `postgres`/`postgres`.

### Troubleshooting

If the dump loads with many `schema "wms" does not exist` errors, the dump assumes the database and schema pre-exist. Fix by creating them manually before loading:

```bash
# Create the database
docker exec ado-analyzer-pg psql -U postgres -c "CREATE DATABASE rapyuta_wms;"

# Create the schema
docker exec ado-analyzer-pg psql -U postgres -d rapyuta_wms -c "CREATE SCHEMA wms;"

# Reload into the correct database
docker exec -i ado-analyzer-pg psql -U postgres -d rapyuta_wms < db_backup_*/rapyuta_wms.sql
```

Repeat for other databases (`rapyuta_owm` with `CREATE SCHEMA owm;`, etc.). The `all.sql` dump may include all databases but is slower to load.

## Discovery Queries

```sql
-- List all databases
\l

-- List tables in current database
\dt

-- Get column names/types for a table
SELECT column_name, data_type FROM information_schema.columns
WHERE table_name = '<table>' ORDER BY ordinal_position;

-- Sample data
SELECT * FROM <table> LIMIT 5;
```

## Databases

Typical OKS dump contains: `gwm_core`, `rapyuta_wms`, `rapyuta_owm`, `oks_wms_interface`, `spicedb`.

### gwm_core — Robot fleet, errors, maps, tasks

Start here for robot errors, task issues, fleet state.

- **`robots_*`** — Robot definitions and state. Look for `name`, `current_mode`, mode fields.
- **`errors_errortype`** — Error definitions. Key: name, error codes, `reporting_component`, `criticality` (1=warning, 2=MA, 3=critical).
- **`errors_erroraction`** — Recovery actions (CLEAR, TERMINATE_TASK, GO_HOME).
- **`errors_autorecoveryaction`** — Auto-recovery config per error type. No rows = robot stays in error until manual clear.
- **`errors_errortype_clearing_options`** — Which actions can clear which errors.
- **`works_*`** — Agent tasks/fragments. Often empty (ephemeral). Check `assignment_data` jsonb.
- **`maps_*`** — Site map, edges, navigation graph.
- **`containers_*`** — Physical container and asset tracking.

### rapyuta_wms — Warehouse management

Start here for WMS/order/inventory issues. WMS owns containers (physical objects with UUIDs).

- **`asn_*`** — Inbound shipment (ASN) tracking
- **`order_*`** — Outbound orders
- **`inventory_*`**, **`stock_*`** — Stock levels by location
- **`container_*`** — Container lifecycle. UUIDs referenced from OWM.
- **`auth_*`**, **`users_*`** — User roles, permissions

### rapyuta_owm — Order World Model

Start here for OWM / warehouse topology and operation issues. OWM manages bins, operations, flows.

- **Bins** — OWM's storage locations (not WMS bins). Discover with `\dt`.
- **Operations** — Key entity. Drive robot work. Look for operation tables for task lifecycle.
- **Flows** — Drive operations. Define sequence/logic that creates and manages operations.
- **Container references** — OWM holds container IDs as UUIDs referencing WMS containers.
- **Tiles, spots, nodes, edges, stations** — Warehouse topology.

### oks_wms_interface — Bridge between GWM and WMS

Mapping records between GWM tasks and WMS operations.

## Example Queries

**Robot errors:**
```sql
SELECT * FROM errors_errortype WHERE name ILIKE '%<error_name>%';
SELECT ar.*, ea.name as action_name FROM errors_autorecoveryaction ar
JOIN errors_erroraction ea ON ar.action_id = ea.id
WHERE ar.error_type_id = <error_id>;
SELECT id, name, current_mode, requested_mode FROM robots_robot WHERE name ILIKE '%<robot>%';
```

**WMS issues:**
```sql
SELECT * FROM <table> WHERE status NOT IN ('expected', 'values') LIMIT 20;
```

**Task/workflow:**
```sql
SELECT * FROM works_agenttask ORDER BY start_time DESC LIMIT 20;
```

## PostgreSQL Deadlock Log Format

**When a ticket involves stuck/frozen/blocked/timeout operations in WMS or OWM, always check for PostgreSQL deadlock evidence.** Deadlocks appear in two places:

### 1. Application logs (asyncpg exception)

The Python application surfaces the PG error but often only shows **one side** of the deadlock:
```
[ERROR] Unexpected DB error
asyncpg.exceptions.DeadlockDetectedError: deadlock detected
File "rapyuta_owm/api/api_v1/operations/routing.py", line 1768, in finalize_bulk_operation
FROM owm.do_bulk_finalize_operations(...)
```
This tells you one participant (`finalize`) but **not the other**.

### 2. PostgreSQL server logs (CRITICAL — contains both sides)

The PG container logs contain the **DETAIL** block with both SQL statements:
```
LOG:  process 123 detected deadlock while waiting for ShareLock on transaction 456 after 1000.123 ms
DETAIL:  Process 123 waits for ShareLock on transaction 456; blocked by process 789.
         Process 789 waits for ShareLock on transaction 012; blocked by process 123.
         Process 123: SELECT FROM owm.do_bulk_finalize_operations(...)
         Process 789: SELECT FROM owm.do_create_simple_operation(...)
HINT:  See server log for query details.
STATEMENT:  SELECT FROM owm.do_bulk_finalize_operations(...)
```

**The DETAIL block names both SQL functions.** This is the only way to identify the exact deadlock pair. In the #97060 incident, the application log showed `finalize` but the PG log revealed the other participant was `createSimpleOperation` — a completely different deadlock than "two concurrent finalize calls."

### Where to find PG logs

- **Postmortem**: Look for `postgres*.log`, `pg*.log`, or `db*.log` in the postmortem extraction. The OKS postmortem tool bundles docker container logs.
- **Loki (production)**: Query with `{hostname=~"<edge>", deployment_name=~"postgres.*"} |~ "(?i)deadlock|lock timeout|waiting for.*Lock"`. Note: PG may log under a different deployment name than `wms_server`.
- **Docker**: `docker logs <postgres_container>` on the edge device.

### Other PG lock contention patterns

Beyond deadlocks, also search for:
- `could not obtain lock` — advisory lock timeout
- `canceling statement due to lock timeout` — statement_timeout hit
- `ERROR: could not serialize access` — serialization failure in SERIALIZABLE isolation
- `waiting for ShareLock/ExclusiveLock on relation` — lock wait (may not deadlock but causes delays)

## Anomaly Patterns

- Status values that seem wrong (e.g., "Completed" when should be "Pending")
- Date/time fields in future or past relative to issue timestamp
- Foreign key references pointing to non-existent records
- Null values in fields that should be populated
- Missing auto-recovery config for errors that should have it
- JSONB array fields growing unexpectedly (append-only arrays not cleared on state rollback/migration)
- Aggregated quantities exceeding assigned quantities (data accumulated across stop/restart cycles)
