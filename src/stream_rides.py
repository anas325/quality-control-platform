"""Kappa speed layer: Kafka rides.bookings -> hourly demand per zone -> PostgreSQL (+ raw bronze in MinIO).

    spark-submit --master spark://spark-master:7077 --total-executor-cores 2 --executor-memory 1g \
        /opt/jobs/stream_rides.py [--scheme taxi_zone|borough] [--from-beginning] [--no-bronze]

Reprocessing (the Kappa "replay"): change the zoning logic (--scheme borough), start from the beginning
of the Kafka log with a fresh checkpoint (--from-beginning --no-bronze). Same code, same log, new output.
Rows are keyed by (zone_scheme, zone_key, window_start), so both versions live side by side.
"""
import argparse

from psycopg2.extras import execute_values
from pyspark.sql import functions as F
from pyspark.sql.types import (DoubleType, IntegerType, StringType, StructField, StructType)

from common import KAFKA, LAKE, ZONE_CSV, get_spark, pg_connect

ap = argparse.ArgumentParser()
ap.add_argument("--scheme", choices=["taxi_zone", "borough"], default="taxi_zone")
ap.add_argument("--topic", default="rides.bookings")
ap.add_argument("--from-beginning", action="store_true")
ap.add_argument("--no-bronze", action="store_true")
ap.add_argument("--max-offsets", type=int, default=200_000, help="max Kafka records per micro-batch")
args = ap.parse_args()

spark = get_spark(f"urbanflow-stream-rides-{args.scheme}")

schema = StructType([
    StructField("ride_id", StringType()), StructField("pickup_ts", StringType()),
    StructField("dropoff_ts", StringType()), StructField("pu_zone", IntegerType()),
    StructField("do_zone", IntegerType()), StructField("passengers", IntegerType()),
    StructField("distance", DoubleType()), StructField("fare", DoubleType()),
    StructField("total_amount", DoubleType()),
])

raw = (spark.readStream.format("kafka")
       .option("kafka.bootstrap.servers", KAFKA).option("subscribe", args.topic)
       .option("startingOffsets", "earliest" if args.from_beginning else "latest")
       .option("maxOffsetsPerTrigger", args.max_offsets)
       .option("failOnDataLoss", "false").load())

events = (raw.select(F.from_json(F.col("value").cast("string"), schema).alias("e"))
          .select("e.*")
          .where(F.col("ride_id").isNotNull())
          .withColumn("pickup_ts", F.to_timestamp("pickup_ts"))
          .withColumn("dropoff_ts", F.to_timestamp("dropoff_ts")))

# ---- zoning logic: THIS is what gets changed before a replay
zones = F.broadcast(spark.read.option("header", True).csv(ZONE_CSV)
                    .select(F.col("LocationID").cast("int").alias("pu_zone"), F.col("Borough").alias("borough")))
keyed = events.join(zones, "pu_zone", "left")
zone_key = (F.col("pu_zone").cast("string") if args.scheme == "taxi_zone"
            else F.coalesce(F.col("borough"), F.lit("Unknown")))
keyed = keyed.withColumn("zone_key", zone_key)

agg = (keyed.withWatermark("pickup_ts", "2 hours")
       .dropDuplicates(["ride_id", "pickup_ts"])                     # idempotent under at-least-once; watermark bounds state
       .groupBy(F.window("pickup_ts", "1 hour").alias("w"), "zone_key")
       .agg(F.count("*").alias("rides"), F.sum("total_amount").alias("revenue"),
            F.avg("fare").alias("avg_fare")))

UPSERT = """
INSERT INTO serving.zone_demand_hourly (zone_scheme, zone_key, window_start, rides, revenue, avg_fare, updated_at)
VALUES %s
ON CONFLICT (zone_scheme, zone_key, window_start) DO UPDATE
SET rides = EXCLUDED.rides, revenue = EXCLUDED.revenue, avg_fare = EXCLUDED.avg_fare, updated_at = now()
"""


def upsert(batch_df, batch_id):
    rows = [(args.scheme, r.zone_key, r.ws, r.rides, r.revenue, r.avg_fare)
            for r in batch_df.select(F.col("w.start").alias("ws"), "zone_key", "rides", "revenue", "avg_fare").collect()]
    if not rows:
        return
    conn = pg_connect()
    try:
        with conn, conn.cursor() as cur:
            execute_values(cur, UPSERT, rows, template="(%s,%s,%s,%s,%s,%s,now())")
    finally:
        conn.close()


ckpt = f"{LAKE}/checkpoints/rides_{args.scheme}"
q1 = (agg.writeStream.queryName(f"rides_{args.scheme}").outputMode("update").foreachBatch(upsert)
      .option("checkpointLocation", ckpt + "/serving").trigger(processingTime="5 seconds").start())

if not args.no_bronze:   # raw events kept (zone ids only) for batch/ML reuse; expires via MinIO lifecycle
    (events.withColumn("pickup_date", F.to_date("pickup_ts"))
     .writeStream.queryName("rides_bronze").format("parquet").partitionBy("pickup_date")
     .option("path", f"{LAKE}/bronze/rides").option("checkpointLocation", ckpt + "/bronze")
     .trigger(processingTime="30 seconds").start())

spark.streams.awaitAnyTermination()
