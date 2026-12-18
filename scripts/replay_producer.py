"""Replay historical NYC taxi rides into Kafka as if they were live bookings.

Event time is preserved (pickup_ts = original pickup time); only the *pacing* is accelerated.
Only zone ids are published (no coordinates) -> data minimisation / GDPR.

    docker compose run --rm tools python /app/scripts/replay_producer.py --speedup 3600
    ... --speedup 0           # as fast as possible (used for Kappa reprocessing tests)
"""
import argparse
import glob
import hashlib
import json
import os
import time

import pandas as pd
from confluent_kafka import Producer

COLS = ["tpep_pickup_datetime", "tpep_dropoff_datetime", "PULocationID", "DOLocationID",
        "passenger_count", "trip_distance", "fare_amount", "total_amount"]


def load(path: str) -> pd.DataFrame:
    df = pd.read_parquet(path, columns=COLS)
    month = os.path.basename(path).split("_")[-1][:7]            # YYYY-MM
    ts = df["tpep_pickup_datetime"]
    df = df[(ts.dt.strftime("%Y-%m") == month)
            & df["PULocationID"].between(1, 265)
            & df["DOLocationID"].between(1, 265)
            & (df["total_amount"] > 0) & (df["total_amount"] < 1000)]
    df = df.sort_values("tpep_pickup_datetime").reset_index(drop=True)
    df["ride_id"] = [hashlib.sha1(f"{os.path.basename(path)}:{i}".encode()).hexdigest()[:16]
                     for i in range(len(df))]
    return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", default="/data/raw/yellow_tripdata_*.parquet")
    ap.add_argument("--topic", default="rides.bookings")
    ap.add_argument("--speedup", type=float, default=3600,
                    help="simulated seconds per wall second (3600 = 1h of data per second); 0 = unthrottled")
    ap.add_argument("--max-events", type=int, default=0, help="stop after N events (0 = all)")
    ap.add_argument("--from", dest="from_ts", default=None, help="skip events before this ISO timestamp")
    a = ap.parse_args()

    p = Producer({"bootstrap.servers": os.getenv("KAFKA_BOOTSTRAP", "kafka:9092"),
                  "linger.ms": 20, "compression.type": "lz4", "enable.idempotence": True})
    sent, t0_event, t0_wall = 0, None, None

    for path in sorted(glob.glob(a.files)):
        df = load(path)
        if a.from_ts:
            df = df[df["tpep_pickup_datetime"] >= pd.Timestamp(a.from_ts)]
        print(f"replaying {path}: {len(df):,} events", flush=True)
        for r in df.itertuples(index=False):
            ev_ts = r.tpep_pickup_datetime
            if t0_event is None:
                t0_event, t0_wall = ev_ts, time.time()
            if a.speedup > 0 and sent % 200 == 0:
                due = t0_wall + (ev_ts - t0_event).total_seconds() / a.speedup
                if due > time.time():
                    time.sleep(due - time.time())
            msg = {"ride_id": r.ride_id,
                   "pickup_ts": ev_ts.isoformat(),
                   "dropoff_ts": r.tpep_dropoff_datetime.isoformat(),
                   "pu_zone": int(r.PULocationID), "do_zone": int(r.DOLocationID),
                   "passengers": None if pd.isna(r.passenger_count) else int(r.passenger_count),
                   "distance": float(r.trip_distance),
                   "fare": float(r.fare_amount), "total_amount": float(r.total_amount)}
            while True:
                try:
                    p.produce(a.topic, key=str(r.PULocationID), value=json.dumps(msg))
                    break
                except BufferError:
                    p.poll(0.5)
            p.poll(0)
            sent += 1
            if sent % 100_000 == 0:
                print(f"  {sent:,} sent (event time {ev_ts})", flush=True)
            if a.max_events and sent >= a.max_events:
                p.flush()
                print(f"done: {sent:,} events")
                return
    p.flush()
    print(f"done: {sent:,} events")


if __name__ == "__main__":
    main()
