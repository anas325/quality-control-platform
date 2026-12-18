#!/bin/bash
# Roles & least-privilege access (GDPR: restrict access by role). Dev passwords come from env.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<EOSQL
-- Debezium: replication + read on the captured table only
CREATE ROLE debezium WITH LOGIN REPLICATION PASSWORD '${DEBEZIUM_PASSWORD}';
GRANT USAGE ON SCHEMA ops TO debezium;
GRANT SELECT ON ops.drivers TO debezium;

-- Analyst / dashboard: aggregated serving data only. No raw driver table, no per-driver state.
CREATE ROLE analyst WITH LOGIN PASSWORD '${ANALYST_PASSWORD}';
GRANT USAGE ON SCHEMA serving, ref TO analyst;
GRANT SELECT ON serving.zone_demand_hourly, serving.zone_demand_history,
                serving.v_zone_supply, serving.v_zone_tension, serving.v_demand_features,
                ref.zones, ref.weather_hourly, ref.holidays TO analyst;
REVOKE ALL ON SCHEMA ops FROM analyst;
EOSQL
