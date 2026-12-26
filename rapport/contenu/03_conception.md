@chapitre Conception du système
@objectifs Répondre à la question « comment faire » en décrivant le comportement du système, la structure de ses données, le modèle de prévision et l'architecture qui les réunit.

## Introduction

Ce chapitre traduit les besoins en une solution technique. Nous utilisons UML pour décrire d'abord les échanges et les traitements, puis les données et l'architecture. Les diagrammes ont été écrits avec PlantUML [@plantuml], ce qui permet de les versionner avec le code.

## Modélisation dynamique

### Diagrammes de séquences

Un diagramme de séquence décrit la collaboration entre des objets au cours du temps [@roques]. Nous en présentons quatre, un par scénario réellement différent.

#### Traitement des réservations

La {fig:seq_courses} décrit le chemin d'une course, de sa publication jusqu'à l'agrégat horaire.

@figure seq_courses Diagramme de séquences « Traitement des réservations » 15.5

Le producteur envoie chaque course de manière asynchrone, avec la zone de départ comme clé. Spark lit ensuite les nouveaux messages par micro-lots. Le filigrane (watermark) de deux heures borne l'état conservé en mémoire : un événement trop ancien par rapport au plus récent observé n'est plus agrégé [@sparkss]. L'écriture dans PostgreSQL est un upsert, de sorte qu'un micro-lot rejoué remplace les valeurs au lieu de les additionner. Une seconde requête, indépendante, conserve les événements bruts dans la zone bronze du lac.

#### Capture de l'état des chauffeurs

La {fig:seq_cdc} montre la capture des changements de la table des chauffeurs.

@figure seq_cdc Diagramme de séquences « Capture de l'état des chauffeurs » 15.5

Debezium lit le journal de transactions de PostgreSQL, sans interroger la table elle-même [@debezium]. Le nom et le téléphone sont exclus avant l'envoi : ils n'entrent jamais dans Kafka. Le job Spark remplace ensuite l'identifiant par une empreinte salée. Un même chauffeur pouvant apparaître plusieurs fois dans un micro-lot, seul son dernier état est conservé.

#### Rejeu du journal

La {fig:seq_rejeu} illustre le retraitement propre à l'architecture Kappa.

L'application est la même que pour le traitement en direct. Seuls le découpage géographique, la position de départ et le point de reprise changent. La colonne `zone_scheme` faisant partie de la clé primaire, les résultats par zone et par arrondissement coexistent et peuvent être comparés avant de basculer d'une version à l'autre.

@figure seq_rejeu Diagramme de séquences « Rejeu du journal Kafka » 15

#### Entraînement et prévision

La {fig:seq_ml} présente le scénario conçu pour le modèle de prévision.

L'entraînement lit les variables déjà préparées dans PostgreSQL, puis ajoute les retards et les moyennes mobiles. Chaque essai est enregistré dans MLflow avec ses paramètres et ses mesures, ce qui rend les comparaisons vérifiables. Les prévisions sont écrites dans la couche de service, que le tableau de bord interroge comme n'importe quel autre indicateur.

@figure seq_ml Diagramme de séquences « Entraînement et prévision » (conception) 13.5

### Diagramme de collaboration

Le diagramme de collaboration, appelé diagramme de communication dans UML 2, met l'accent sur les liens entre objets plutôt que sur le temps. La {fig:collaboration} reprend le traitement des réservations sous cet angle.

Le job `stream_rides` occupe une position centrale : il est le seul à connaître à la fois Kafka, le référentiel des zones, le lac et la base de service. Le producteur et l'exploitant ne se connaissent pas. Ils peuvent donc évoluer séparément, et l'arrêt de l'un n'interrompt pas l'autre.

@figure collaboration Diagramme de collaboration du traitement des réservations 12.5

### Diagramme d'états-transitions

La {fig:etat_chauffeur} décrit le cycle de vie du statut d'un chauffeur, limité par la base à trois valeurs.

@figure etat_chauffeur Diagramme d'états-transitions du statut d'un chauffeur 11

Seul l'état « disponible » compte dans le calcul de l'offre. Le diagramme représente le comportement métier attendu. Dans notre environnement de test, le simulateur choisit le statut suivant au hasard et ne respecte donc pas toujours ces transitions.

### Diagrammes d'activité

La {fig:act_batch} présente la constitution de l'historique, et la {fig:act_stream} le parcours d'un événement dans le traitement en flux.

@figure act_batch Diagramme d'activité de la constitution de l'historique 9.8

Les fichiers mensuels sont lus un par un, car le type de certaines colonnes change d'un mois à l'autre. Les données suivent ensuite une progression en couches : la zone silver contient les courses nettoyées, la zone gold les agrégats horaires. La météo et les jours fériés sont chargés en dernier, puisque leur période est déduite de l'historique présent en base.

Dans le traitement en flux, trois contrôles se succèdent : la validité du message, son retard et son unicité. Un événement en retard est absent de l'agrégat mais reste présent dans la zone bronze. Cette distinction s'est révélée importante lors de la validation, comme nous le montrons au chapitre 4.

@figure act_stream Diagramme d'activité du traitement d'un événement de course 7.4

## Modélisation statique

### Diagramme de classes

La {fig:classes} présente les classes du domaine, avec leurs attributs et leurs principales opérations.

@figure classes Diagramme de classes 16

La classe `Chauffeur` contient les données d'identification et reste dans le système source. La classe `EtatChauffeur` en est la version pseudonymisée, seule utilisée pour l'analyse. Une course alimente deux agrégats : `DemandeHoraire`, calculé en flux, et `DemandeHistorique`, calculé par lots pour l'apprentissage. La course elle-même n'est pas une table relationnelle : elle existe sous forme de message Kafka et de fichiers Parquet.

### Modèle relationnel

Le passage du diagramme de classes au modèle relationnel suit trois règles :

- chaque classe persistante devient une table et son identifiant devient la clé primaire,
- une association « un à plusieurs » se traduit par la présence de l'identifiant du côté « plusieurs »,
- une classe d'agrégat reçoit une clé primaire composée des dimensions de regroupement.

Les tables sont réparties dans trois schémas : `ops` pour le système source, `ref` pour les données de référence et `serving` pour les résultats. Dans la notation ci-dessous, la clé primaire est en gras et le symbole # signale une référence logique.

@relations
ops.drivers|driver_id|full_name, phone, status, #zone_id, updated_at
ref.zones|location_id|borough, zone, service_zone
ref.weather_hourly|hour_start|temperature_c, precipitation_mm, snowfall_cm, wind_kmh, weather_code
ref.holidays|holiday_date|name
serving.zone_demand_hourly|zone_scheme, zone_key, window_start|rides, revenue, avg_fare, updated_at
serving.zone_demand_history|#zone_id, hour_start|rides, revenue, avg_fare, avg_distance
serving.driver_state|driver_key|status, #zone_id, updated_at, ingested_at
@fin

Les références ne sont pas déclarées comme contraintes dans la base. Dans un chargement analytique, les tables sont vidées et rechargées indépendamment, et une contrainte imposerait un ordre strict. La cohérence des zones est assurée par les filtres appliqués à l'entrée, qui limitent les identifiants à l'intervalle de 1 à 265.

Trois vues complètent ces tables. `v_zone_supply` compte les chauffeurs disponibles par zone, `v_zone_tension` rapproche cette offre de la dernière fenêtre de demande et `v_demand_features` réunit la demande, le calendrier et la météo.

### Dictionnaire de données

Le {tab:dictionnaire} décrit les colonnes des sept tables. La colonne « Clé étrangère » indique les références logiques.

@dictionnaire

## Conception du modèle de prévision

### Formulation du problème

Nous cherchons à prédire le nombre de courses au départ d'une zone pendant l'heure suivante. Il s'agit d'une régression supervisée sur des séries temporelles, avec une observation par zone et par heure.

La vue `v_demand_features` ne contient que les couples zone-heure ayant enregistré au moins une course. Or l'absence de course est une information. La préparation doit donc compléter la grille avec des zéros : sur la période étudiée, 58 % des 572 208 couples possibles, soit 262 zones et 2 184 heures, n'ont aucune course. Sans cette étape, le modèle surestimerait la demande des zones calmes.

### Variables explicatives

Le {tab:variables} présente les variables retenues.

@tableau variables Variables explicatives du modèle
@largeurs 3.4 7.4 5.2
| Groupe | Variables | Origine |
| Calendrier | Heure, jour de la semaine, week-end, jour férié | `v_demand_features` |
| Météo | Température, pluie, neige, vent, code météo | Open-Meteo [@openmeteo] |
| Retards | Demande à H-1, H-2, H-3, H-24 et H-168 | À calculer avec Spark |
| Tendance | Moyennes mobiles sur 3 h et 24 h | À calculer avec Spark |
| Espace | Identifiant de zone, arrondissement | `ref.zones` |

Toutes les variables de demande sont calculées avec des heures strictement antérieures à l'heure prédite, afin d'éviter une fuite d'information. En production, la météo observée devra être remplacée par une prévision météo, puisque celle de l'heure suivante n'est pas encore connue.

### Choix de l'algorithme

Nous avons retenu une régression par arbres de décision boostés (Gradient-Boosted Trees, GBT). Cette méthode construit des arbres successifs, chacun corrigeant les erreurs des précédents [@friedman]. Elle capte des relations non linéaires, par exemple l'effet de l'heure qui diffère entre la semaine et le week-end, sans exiger de normalisation des variables. Son implémentation `GBTRegressor` dans Spark MLlib [@mllib] s'exécute sur le même cluster que le reste du pipeline.

### Protocole d'évaluation

Un tirage aléatoire mélangerait le passé et le futur. Nous découpons donc les données dans l'ordre du temps :

- apprentissage du 1er janvier au 29 février 2024,
- validation du 1er au 17 mars 2024, pour choisir la profondeur, le nombre d'arbres et le pas d'apprentissage,
- test du 18 au 31 mars 2024, utilisé une seule fois pour le résultat final.

Deux mesures sont calculées. L'erreur absolue moyenne (MAE) s'interprète directement en nombre de courses. La racine de l'erreur quadratique moyenne (RMSE) pénalise davantage les grandes erreurs, les plus coûteuses pour placer des chauffeurs. Le modèle devra dépasser des références naïves, comme la demande observée à la même heure une semaine plus tôt. Chaque essai sera suivi dans MLflow [@mlflow].

## Architecture de l'application

### Architecture logicielle

La {fig:composants} présente les composants de la plateforme et leurs échanges.

L'architecture sépare cinq responsabilités : les sources, le transport, le traitement, le stockage et la restitution. Kafka découple les producteurs des traitements. PostgreSQL joue deux rôles, isolés par schéma : base opérationnelle des chauffeurs et couche de service. Le lac S3 conserve les données volumineuses au format Parquet, ainsi que les points de reprise de Spark. Les traits pointillés relient les composants conçus mais non finalisés.

@figure composants Diagramme de composants 14.5

### Architecture matérielle

La {fig:deploiement} montre le déploiement sur une machine unique.

Chaque nœud interne est un conteneur Docker, relié aux autres par un réseau privé. Le nœud `spark-master` héberge aussi le programme pilote des jobs, qui écrit les agrégats dans PostgreSQL, tandis que `spark-worker` exécute les calculs distribués. Kafka fonctionne avec un seul nœud et un facteur de réplication de 1 : ce choix convient au développement, mais n'offre pas de tolérance à la panne d'une machine.

@figure deploiement Diagramme de déploiement 12.5

## Conclusion

Nous avons décrit le comportement du système, ses données, le protocole prévu pour le modèle et l'architecture d'ensemble. Le chapitre suivant présente la mise en œuvre de cette conception et les résultats obtenus.
