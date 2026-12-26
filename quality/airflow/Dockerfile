FROM apache/airflow:3.4.1-python3.12

# Great Expectations vit dans son propre Python : ses bibliothèques ne se mélangent pas à celles d'Airflow.
USER root
RUN mkdir -p /opt/qualite/resultats && chown -R airflow:0 /opt/qualite
USER airflow
COPY requirements.txt /tmp/requirements.txt
RUN python -m venv /opt/qualite/python \
 && /opt/qualite/python/bin/pip install --no-cache-dir -r /tmp/requirements.txt
