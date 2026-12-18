"""Simulate drivers changing status/zone in PostgreSQL -> captured by Debezium (CDC).

    docker compose run --rm tools python /app/scripts/driver_simulator.py --rate 20
"""
import argparse
import os
import random
import time

import psycopg2

HOTSPOTS = [132, 138, 161, 162, 186, 230, 236, 237, 142, 79]   # busy NYC zones
STATUSES = ["available", "available", "busy", "busy", "offline"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rate", type=int, default=20, help="driver updates per second")
    ap.add_argument("--duration", type=int, default=0, help="seconds (0 = forever)")
    a = ap.parse_args()

    conn = psycopg2.connect(host=os.getenv("PG_HOST", "postgres"), dbname=os.getenv("PG_DB", "urbanflow"),
                            user=os.getenv("PG_USER", "urbanflow"), password=os.getenv("PG_PASSWORD", "urbanflow_dev"))
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute("SELECT min(driver_id), max(driver_id) FROM ops.drivers")
    lo, hi = cur.fetchone()
    start = time.time()
    while not a.duration or time.time() - start < a.duration:
        for _ in range(a.rate):
            zone = random.choice(HOTSPOTS) if random.random() < 0.3 else random.randint(1, 263)
            cur.execute("UPDATE ops.drivers SET status=%s, zone_id=%s, updated_at=now() WHERE driver_id=%s",
                        (random.choice(STATUSES), zone, random.randint(lo, hi)))
        time.sleep(1)


if __name__ == "__main__":
    main()
