# UrbanFlow — data layer (PostgreSQL + Debezium + Kafka + Spark + MinIO)

Kappa architecture: one streaming code path; reprocessing = replay the Kafka log.

![alt text](image.png)

```
NYC TLC parquet ──replay_producer──▶ Kafka rides.bookings ──▶ Spark stream_rides ──▶ Postgres serving.zone_demand_hourly
                                                          └──▶ MinIO bronze/rides
PG ops.drivers ──Debezium──▶ Kafka pg.ops.drivers ──▶ Spark stream_drivers ──▶ Postgres serving.driver_state (pseudonymised)
TLC parquet ──▶ Spark batch_history ──▶ MinIO silver/gold ──▶ Postgres serving.zone_demand_history (ML backfill)
```

## Run (PowerShell, from repo root; start Docker Desktop first)

```powershell
python scripts/download_tlc.py                 # 3 months of Yellow Taxi (2024-01..03) + zone lookup
docker compose up -d --build                   # postgres, kafka, connect, minio, spark (+ init jobs)
docker compose ps -a                           # kafka-init, connector-init should be Exited (0)
docker compose run --rm tools python /app/scripts/init_lake.py   # create S3 bucket + retention rule

# 1. batch backfill (run first, it loads ref.zones)
docker compose exec spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 --executor-memory 2g --py-files /opt/jobs/common.py /opt/jobs/batch_history.py

# 1b. weather (Open-Meteo) + NY/US holidays -> ref.weather_hourly, ref.holidays
docker compose run --rm tools python /app/scripts/load_context.py

# 2. streaming jobs (one terminal each, or add -d to exec)
docker compose exec -d spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 --total-executor-cores 1 --executor-memory 1g --py-files /opt/jobs/common.py /opt/jobs/stream_drivers.py
docker compose exec -d spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 --total-executor-cores 2 --executor-memory 1g --py-files /opt/jobs/common.py /opt/jobs/stream_rides.py

# 3. feed them
docker compose run --rm tools python /app/scripts/driver_simulator.py --rate 20
docker compose run --rm tools python /app/scripts/replay_producer.py --speedup 3600   # 1h of rides / second
```

Shortcut for steps 2-3 (idempotent): `.\scripts\start_streaming.ps1` (options: `-NoReplay`, `-NoDrivers`, `-Speedup 600`, `-FromBeginning`).

Monitoring: Grafana `localhost:3000` (user `admin`, password `GRAFANA_PASSWORD`, default in compose) -> dashboard *UrbanFlow pipeline health*; Prometheus `localhost:9090`.
Metrics come from `monitoring/exporter.py` (Kafka offsets, Postgres freshness, CDC lag, Spark cluster, Debezium status) and Spark's own Prometheus servlet (streaming input/processing rate, batch latency; scraped on driver ports 4040-4043).

pgAdmin: `localhost:5050` (`PGADMIN_EMAIL` / `PGADMIN_PASSWORD`, defaults in compose); the Postgres server is pre-registered, enter the `urbanflow` DB password when asked.

UIs: Spark `localhost:8080`, S3 store (RustFS) console `localhost:9001`, Debezium `localhost:8083/connectors`. Postgres `localhost:5432`.

Check: `SELECT * FROM serving.v_zone_tension WHERE in_tension ORDER BY rides_per_driver DESC;`

## Kappa reprocessing demo
Change the zoning logic (`--scheme borough` in `stream_rides.py`, or edit the `zone_key` expression), then replay the whole log with a fresh checkpoint:
```powershell
docker compose exec spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 --total-executor-cores 2 --executor-memory 1g --py-files /opt/jobs/common.py /opt/jobs/stream_rides.py --scheme borough --from-beginning --no-bronze
```
Both schemes coexist in `serving.zone_demand_hourly` (`zone_scheme` column).
**Limits for the report:** replay only reaches back as far as Kafka retention (`RIDES_RETENTION_MS`, default 7 days — raise it or tier to the lake for longer history); a full replay costs disk + broker I/O + Spark compute proportional to the log size.

## GDPR measures implemented
| Measure | Where |
|---|---|
| Aggregate by zone, no coordinates | TLC data only has zone ids; events/producer publish zone ids only |
| Pseudonymised driver ids (salted SHA-256) | `src/stream_drivers.py` (`PSEUDO_SALT`) |
| Direct identifiers never captured | `column.exclude.list` for `full_name`, `phone` in `debezium/drivers-connector.json` |
| Role-based access | `sql/02_roles.sh` (`analyst` sees aggregates/views only; `debezium` replication only) |
| Retention | Kafka `retention.ms`, MinIO lifecycle on `bronze/` (90 d), `scripts/retention.py` for Postgres |

## Notes
- Dev credentials are defaults in `docker-compose.yml`; override via `.env`.
- Timestamps: TLC times are NYC local; treated as naive/UTC consistently end to end.
- Weather + holidays: `ref.weather_hourly`, `ref.holidays`, joined in view `serving.v_demand_features` (ML base). On an existing DB volume, apply the new DDL from `sql/01_schema.sql` by hand (init scripts only run on a fresh volume).
- Not done yet (next steps): MLlib/MLflow (lags + rolling means), dashboard.
