@annexe ANNEXE A : Guide de démarrage

Les commandes suivantes s'exécutent dans PowerShell, depuis la racine du projet, avec Docker Desktop démarré.

```
python scripts/download_tlc.py
docker compose up -d --build
docker compose run --rm tools python /app/scripts/init_lake.py
docker compose exec spark-master /opt/spark/bin/spark-submit `
  --master spark://spark-master:7077 --executor-memory 2g `
  --py-files /opt/jobs/common.py /opt/jobs/batch_history.py
docker compose run --rm tools python /app/scripts/load_context.py
.\scripts\start_streaming.ps1
```

Ces commandes téléchargent les données, démarrent les services, créent le lac, constituent l'historique, chargent la météo et les jours fériés, puis lancent les flux. Le {tab:ports} indique l'adresse de chaque interface.

@tableau ports Adresses des interfaces
@largeurs 6 10
| Interface | Adresse |
| Grafana | `http://localhost:3000` |
| Prometheus | `http://localhost:9090` |
| Spark | `http://localhost:8080` |
| pgAdmin | `http://localhost:5050` |
| Console du lac | `http://localhost:9001` |
| Debezium | `http://localhost:8083/connectors` |

@annexe ANNEXE B : Extraits de code

L'extrait suivant calcule les zones en tension en SQL. La fonction `greatest` évite une division par zéro lorsqu'aucun chauffeur n'est disponible.

```
SELECT z.location_id AS zone_id, z.zone, z.borough, d.window_start,
       d.rides,
       coalesce(s.available_drivers, 0) AS available_drivers,
       round(d.rides::numeric
         / greatest(coalesce(s.available_drivers, 0), 1), 2)
         AS rides_per_driver,
       (d.rides::numeric
         / greatest(coalesce(s.available_drivers, 0), 1)) > 3
         AS in_tension
FROM d
JOIN ref.zones z ON z.location_id = d.zone_id
LEFT JOIN serving.v_zone_supply s ON s.zone_id = d.zone_id;
```

L'extrait suivant pseudonymise les chauffeurs, puis supprime l'identifiant d'origine avant toute écriture.

```
drivers = (raw.select(F.from_json(F.col("value").cast("string"),
                                  schema).alias("e")).select("e.*")
           .where(F.col("driver_id").isNotNull())
           .withColumn("driver_key",
               F.sha2(F.concat(F.lit(SALT),
                      F.col("driver_id").cast("string")), 256))
           .withColumn("updated_at", F.to_timestamp("updated_at"))
           .drop("driver_id"))
```

La commande suivante lance le rejeu du journal avec un découpage par arrondissement.

```
docker compose exec spark-master /opt/spark/bin/spark-submit `
  --master spark://spark-master:7077 --total-executor-cores 2 `
  --executor-memory 1g --py-files /opt/jobs/common.py `
  /opt/jobs/stream_rides.py --scheme borough --from-beginning --no-bronze
```

@annexe ANNEXE C : Interfaces complémentaires

La {fig:e_grafana_bas} présente la partie basse du tableau de bord de supervision, et la {fig:e_prometheus} la liste des cibles de Prometheus.

@figure e_grafana_bas Indicateurs complémentaires dans Grafana 15.5

Ces panneaux suivent le retard de la capture, l'utilisation des cœurs, la répartition des chauffeurs par statut, le nombre de lignes par table et les applications actives.

@figure e_prometheus Cibles surveillées par Prometheus 15.5

Deux des quatre ports réservés aux applications Spark sont signalés comme inactifs. Cette situation est normale : Prometheus surveille quatre emplacements, alors que deux applications seulement sont en cours d'exécution.
