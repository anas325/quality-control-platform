import os

import psycopg2
from pyspark.sql import SparkSession


def get_spark(app: str) -> SparkSession:
    return (SparkSession.builder.appName(app)
            .config("spark.sql.session.timeZone", "UTC")
            .config("spark.sql.shuffle.partitions", "8")
            .config("spark.ui.prometheus.enabled", "true")
            .config("spark.sql.streaming.metricsEnabled", "true")
            .config("spark.metrics.conf.*.sink.prometheusServlet.class", "org.apache.spark.metrics.sink.PrometheusServlet")
            .config("spark.metrics.conf.*.sink.prometheusServlet.path", "/metrics/prometheus")
            .config("spark.hadoop.fs.s3a.endpoint", os.environ["S3_ENDPOINT"])
            .config("spark.hadoop.fs.s3a.access.key", os.environ["S3_ACCESS_KEY"])
            .config("spark.hadoop.fs.s3a.secret.key", os.environ["S3_SECRET_KEY"])
            .config("spark.hadoop.fs.s3a.path.style.access", "true")
            .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
            .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
            .getOrCreate())


KAFKA = os.getenv("KAFKA_BOOTSTRAP", "kafka:9092")
PG_URL = f"jdbc:postgresql://{os.getenv('PG_HOST', 'postgres')}:5432/{os.getenv('PG_DB', 'urbanflow')}"
PG_PROPS = {"user": os.getenv("PG_USER", "urbanflow"),
            "password": os.getenv("PG_PASSWORD", "urbanflow_dev"),
            "driver": "org.postgresql.Driver"}
LAKE = "s3a://lake"
ZONE_CSV = "/data/ref/taxi_zone_lookup.csv"


def pg_connect():
    return psycopg2.connect(host=os.getenv("PG_HOST", "postgres"), dbname=os.getenv("PG_DB", "urbanflow"),
                            user=PG_PROPS["user"], password=PG_PROPS["password"])
