FROM apache/spark:3.5.3-python3

USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl python3-pip \
 && rm -rf /var/lib/apt/lists/*
RUN pip3 install --no-cache-dir psycopg2-binary pandas pyarrow

# Connectors baked into the image (no --packages download at submit time):
# Kafka source, S3A (MinIO), PostgreSQL JDBC.
ARG M=https://repo1.maven.org/maven2
RUN cd /opt/spark/jars && for u in \
    org/apache/spark/spark-sql-kafka-0-10_2.12/3.5.3/spark-sql-kafka-0-10_2.12-3.5.3.jar \
    org/apache/spark/spark-token-provider-kafka-0-10_2.12/3.5.3/spark-token-provider-kafka-0-10_2.12-3.5.3.jar \
    org/apache/kafka/kafka-clients/3.4.1/kafka-clients-3.4.1.jar \
    org/apache/commons/commons-pool2/2.11.1/commons-pool2-2.11.1.jar \
    org/apache/hadoop/hadoop-aws/3.3.4/hadoop-aws-3.3.4.jar \
    com/amazonaws/aws-java-sdk-bundle/1.12.262/aws-java-sdk-bundle-1.12.262.jar \
    org/postgresql/postgresql/42.7.3/postgresql-42.7.3.jar ; \
    do curl -fsSLO "$M/$u" || exit 1 ; done

USER spark
