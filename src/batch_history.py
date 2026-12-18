"""Batch backfill: raw TLC parquet -> silver (clean trips) -> gold (hourly demand per zone).

    spark-submit --master spark://spark-master:7077 --executor-memory 2g /opt/jobs/batch_history.py

Outputs
  s3a://lake/silver/trips/            cleaned trips (no coordinates exist in this dataset: zone ids only)
  s3a://lake/gold/zone_demand_hourly/ hourly rides per pickup zone (ML training base)
  postgres serving.zone_demand_history, ref.zones
"""
import glob
import os
import re

from pyspark.sql import functions as F

from common import LAKE, PG_PROPS, PG_URL, ZONE_CSV, get_spark

spark = get_spark("urbanflow-batch-history")

# ---- reference zones -> lake + Postgres
zones = (spark.read.option("header", True).csv(ZONE_CSV)
         .select(F.col("LocationID").cast("int").alias("location_id"),
                 F.col("Borough").alias("borough"), F.col("Zone").alias("zone"),
                 F.col("service_zone")))
zones.write.mode("overwrite").parquet(f"{LAKE}/ref/zones")
zones.write.mode("overwrite").option("truncate", True).jdbc(PG_URL, "ref.zones", properties=PG_PROPS)

# ---- bronze -> silver. Files are read one by one: column types drift between months.
parts = []
for path in sorted(glob.glob("/data/raw/yellow_tripdata_*.parquet")):
    ym = re.search(r"(\d{4})-(\d{2})", os.path.basename(path))
    df = (spark.read.parquet(path)
          .select(F.col("tpep_pickup_datetime").cast("timestamp").alias("pickup_ts"),
                  F.col("tpep_dropoff_datetime").cast("timestamp").alias("dropoff_ts"),
                  F.col("PULocationID").cast("int").alias("pu_zone"),
                  F.col("DOLocationID").cast("int").alias("do_zone"),
                  F.col("passenger_count").cast("int").alias("passengers"),
                  F.col("trip_distance").cast("double").alias("distance"),
                  F.col("fare_amount").cast("double").alias("fare"),
                  F.col("total_amount").cast("double").alias("total_amount"))
          .where(F.date_format("pickup_ts", "yyyy-MM") == f"{ym.group(1)}-{ym.group(2)}"))  # drop stray dates
    parts.append(df)
trips = parts[0]
for p in parts[1:]:
    trips = trips.unionByName(p)

silver = (trips
          .where(F.col("pu_zone").between(1, 265) & F.col("do_zone").between(1, 265))
          .where((F.col("total_amount") > 0) & (F.col("total_amount") < 1000))
          .where((F.col("distance") >= 0) & (F.col("distance") < 200))
          .where(F.col("dropoff_ts") >= F.col("pickup_ts"))
          .dropDuplicates(["pickup_ts", "dropoff_ts", "pu_zone", "do_zone", "total_amount"])
          .withColumn("pickup_date", F.to_date("pickup_ts")))
silver.write.mode("overwrite").partitionBy("pickup_date").parquet(f"{LAKE}/silver/trips")

# ---- silver -> gold
silver = spark.read.parquet(f"{LAKE}/silver/trips")
gold = (silver.groupBy(F.col("pu_zone").alias("zone_id"), F.date_trunc("hour", "pickup_ts").alias("hour_start"))
        .agg(F.count("*").alias("rides"), F.sum("total_amount").alias("revenue"),
             F.avg("fare").alias("avg_fare"), F.avg("distance").alias("avg_distance")))
gold.write.mode("overwrite").parquet(f"{LAKE}/gold/zone_demand_hourly")
(spark.read.parquet(f"{LAKE}/gold/zone_demand_hourly")
 .write.mode("overwrite").option("truncate", True).option("batchsize", 5000)
 .jdbc(PG_URL, "serving.zone_demand_history", properties=PG_PROPS))

print("silver rows:", silver.count(), "| gold rows:", gold.count())
spark.stop()
