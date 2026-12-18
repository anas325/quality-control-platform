"""CDC consumer: Debezium topic pg.ops.drivers -> pseudonymised driver state in PostgreSQL + MinIO.

    spark-submit --master spark://spark-master:7077 --total-executor-cores 1 --executor-memory 1g \
        /opt/jobs/stream_drivers.py

GDPR: driver_id is replaced by sha256(salt || driver_id) before it leaves this job; name/phone are
already excluded at the Debezium source and never reach Kafka.
"""
import os

from psycopg2.extras import execute_values
from pyspark.sql import Window
from pyspark.sql import functions as F
from pyspark.sql.types import IntegerType, LongType, StringType, StructField, StructType

from common import KAFKA, LAKE, get_spark, pg_connect

SALT = os.environ["PSEUDO_SALT"]
spark = get_spark("urbanflow-stream-drivers")

schema = StructType([
    StructField("driver_id", IntegerType()), StructField("status", StringType()),
    StructField("zone_id", IntegerType()), StructField("updated_at", StringType()),
    StructField("__op", StringType()), StructField("__source_ts_ms", LongType()),
    StructField("__deleted", StringType()),
])

raw = (spark.readStream.format("kafka")
       .option("kafka.bootstrap.servers", KAFKA).option("subscribe", "pg.ops.drivers")
       .option("startingOffsets", "earliest").option("failOnDataLoss", "false").load())

drivers = (raw.select(F.from_json(F.col("value").cast("string"), schema).alias("e")).select("e.*")
           .where(F.col("driver_id").isNotNull())
           .withColumn("driver_key", F.sha2(F.concat(F.lit(SALT), F.col("driver_id").cast("string")), 256))
           .withColumn("updated_at", F.to_timestamp("updated_at"))
           .drop("driver_id"))                                        # raw id never persisted downstream

UPSERT = """
INSERT INTO serving.driver_state (driver_key, status, zone_id, updated_at, ingested_at)
VALUES %s
ON CONFLICT (driver_key) DO UPDATE
SET status = EXCLUDED.status, zone_id = EXCLUDED.zone_id,
    updated_at = EXCLUDED.updated_at, ingested_at = now()
"""


def apply(batch_df, batch_id):
    if batch_df.isEmpty():
        return
    batch_df.write.mode("append").parquet(f"{LAKE}/bronze/drivers_cdc")      # pseudonymised history

    w = Window.partitionBy("driver_key").orderBy(F.col("__source_ts_ms").desc())
    latest = batch_df.withColumn("rn", F.row_number().over(w)).where("rn = 1").collect()
    # Row[...] not attribute access: pyspark Row refuses attributes starting with "__"
    upserts = [(r["driver_key"], r["status"], r["zone_id"], r["updated_at"]) for r in latest if r["__deleted"] != "true"]
    deletes = [(r["driver_key"],) for r in latest if r["__deleted"] == "true"]

    conn = pg_connect()
    try:
        with conn, conn.cursor() as cur:
            if upserts:
                execute_values(cur, UPSERT, upserts, template="(%s,%s,%s,%s,now())")
            for d in deletes:
                cur.execute("DELETE FROM serving.driver_state WHERE driver_key = %s", d)
    finally:
        conn.close()


(drivers.writeStream.queryName("drivers_cdc").foreachBatch(apply)
 .option("checkpointLocation", f"{LAKE}/checkpoints/drivers")
 .trigger(processingTime="5 seconds").start().awaitTermination())
