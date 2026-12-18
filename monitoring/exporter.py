"""Pipeline health exporter: Kafka offsets, Postgres freshness, Spark cluster, Debezium connector.
Every scrape queries the sources live; a failing source shows up as urbanflow_source_up{source}=0.
"""
import json
import os
import time
import urllib.request

import psycopg2
from confluent_kafka import Consumer
from prometheus_client import start_http_server
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily, REGISTRY

TOPICS = ["rides.bookings", "pg.ops.drivers"]
KAFKA = os.getenv("KAFKA_BOOTSTRAP", "kafka:9092")


def http_json(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return json.load(r)


class UrbanFlowCollector:
    def __init__(self):
        self.consumer = Consumer({"bootstrap.servers": KAFKA, "group.id": "urbanflow-exporter",
                                  "enable.auto.commit": False})

    def kafka(self):
        m = CounterMetricFamily("urbanflow_kafka_topic_messages", "Messages ever written (sum of end offsets)", labels=["topic"])
        md = self.consumer.list_topics(timeout=5)
        for t in TOPICS:
            if t not in md.topics:
                continue
            total = 0
            for p in md.topics[t].partitions:
                lo, hi = self.consumer.get_watermark_offsets(__import__("confluent_kafka").TopicPartition(t, p), timeout=5)
                total += hi
            m.add_metric([t], total)
        return [m]

    def postgres(self):
        conn = psycopg2.connect(host=os.getenv("PG_HOST", "postgres"), dbname=os.getenv("PG_DB", "urbanflow"),
                                user=os.getenv("PG_USER", "urbanflow"), password=os.getenv("PG_PASSWORD", "urbanflow_dev"),
                                connect_timeout=5)
        rows_m = GaugeMetricFamily("urbanflow_table_rows", "Row count", labels=["table"])
        age_m = GaugeMetricFamily("urbanflow_serving_last_update_age_seconds", "Seconds since last write", labels=["table"])
        drv_m = GaugeMetricFamily("urbanflow_drivers", "Drivers by status in serving.driver_state", labels=["status"])
        tension = GaugeMetricFamily("urbanflow_zones_in_tension", "Zones with rides per driver above threshold")
        cdc = GaugeMetricFamily("urbanflow_cdc_lag_seconds", "Newest ops.drivers change minus newest change in serving")
        try:
            with conn, conn.cursor() as cur:
                cur.execute("""
                  SELECT 'zone_demand_hourly', count(*), extract(epoch FROM now()-max(updated_at)) FROM serving.zone_demand_hourly
                  UNION ALL SELECT 'driver_state', count(*), extract(epoch FROM now()-max(ingested_at)) FROM serving.driver_state
                  UNION ALL SELECT 'zone_demand_history', count(*), NULL FROM serving.zone_demand_history""")
                for t, n, age in cur.fetchall():
                    rows_m.add_metric([t], n)
                    if age is not None:
                        age_m.add_metric([t], float(age))
                cur.execute("SELECT status, count(*) FROM serving.driver_state GROUP BY 1")
                for s, n in cur.fetchall():
                    drv_m.add_metric([s], n)
                cur.execute("SELECT count(*) FILTER (WHERE in_tension) FROM serving.v_zone_tension")
                tension.add_metric([], cur.fetchone()[0])
                cur.execute("SELECT extract(epoch FROM (SELECT max(updated_at) FROM ops.drivers) - (SELECT max(updated_at) FROM serving.driver_state))")
                v = cur.fetchone()[0]
                if v is not None:
                    cdc.add_metric([], float(v))
        finally:
            conn.close()
        return [rows_m, age_m, drv_m, tension, cdc]

    def spark(self):
        j = http_json("http://spark-master:8080/json/")
        out = []
        for name, key, doc in [("urbanflow_spark_workers_alive", "aliveworkers", "Alive workers"),
                               ("urbanflow_spark_cores_total", "cores", "Cores"),
                               ("urbanflow_spark_cores_used", "coresused", "Cores in use")]:
            g = GaugeMetricFamily(name, doc); g.add_metric([], j[key]); out.append(g)
        apps = GaugeMetricFamily("urbanflow_spark_app_running", "Running Spark applications", labels=["app"])
        for a in j.get("activeapps", []):
            apps.add_metric([a["name"]], 1)
        return out + [apps]

    def connector(self):
        s = http_json("http://connect:8083/connectors/drivers-cdc/status")
        ok = s["connector"]["state"] == "RUNNING" and all(t["state"] == "RUNNING" for t in s["tasks"])
        g = GaugeMetricFamily("urbanflow_debezium_connector_up", "1 if connector and tasks are RUNNING", labels=["connector"])
        g.add_metric(["drivers-cdc"], 1 if ok else 0)
        return [g]

    def collect(self):
        up = GaugeMetricFamily("urbanflow_source_up", "1 if the source could be queried", labels=["source"])
        for name, fn in [("kafka", self.kafka), ("postgres", self.postgres), ("spark", self.spark), ("debezium", self.connector)]:
            try:
                yield from fn()
                up.add_metric([name], 1)
            except Exception as e:  # keep serving the other sources
                print(f"{name} failed: {e}", flush=True)
                up.add_metric([name], 0)
        yield up


if __name__ == "__main__":
    REGISTRY.register(UrbanFlowCollector())
    start_http_server(9108)
    print("exporter on :9108", flush=True)
    while True:
        time.sleep(3600)
