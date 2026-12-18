"""GDPR retention: purge serving rows older than N days (processing time, not event time).

Kafka topic retention (rides.bookings) and the MinIO lifecycle rule (bronze/) are set in docker-compose.yml.

    docker compose run --rm tools python /app/scripts/retention.py --days 90
"""
import argparse
import os

import psycopg2


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=90)
    a = ap.parse_args()
    conn = psycopg2.connect(host=os.getenv("PG_HOST", "postgres"), dbname=os.getenv("PG_DB", "urbanflow"),
                            user=os.getenv("PG_USER", "urbanflow"), password=os.getenv("PG_PASSWORD", "urbanflow_dev"))
    with conn, conn.cursor() as cur:
        for table in ("serving.zone_demand_hourly", "serving.driver_state"):
            col = "updated_at" if table.endswith("hourly") else "ingested_at"
            cur.execute(f"DELETE FROM {table} WHERE {col} < now() - %s * interval '1 day'", (a.days,))
            print(f"{table}: {cur.rowcount} rows purged")


if __name__ == "__main__":
    main()
