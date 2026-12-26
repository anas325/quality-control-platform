@chapitre Réalisation du système
@objectifs Présenter l'environnement de travail, la mise en œuvre du pipeline, ses principales interfaces et les résultats mesurés, en distinguant ce qui fonctionne de ce qui reste à finaliser.

## Introduction

Ce chapitre décrit d'abord l'environnement matériel et logiciel. Il expose ensuite la mise en œuvre des flux et des mesures de protection des données, les interfaces de la plateforme, puis les résultats obtenus sur trois mois de données réelles.

## Environnement de développement

### Environnement matériel

Le développement, les tests et la démonstration ont été réalisés sur un ordinateur portable unique, décrit dans le {tab:materiel}.

@tableau materiel Environnement matériel
@largeurs 5.5 10.5
| Élément | Caractéristique |
| Processeur | Intel Core i7-11370H à 3,30 GHz, 8 processeurs logiques |
| Mémoire vive | 16 Go, dont 7,6 Go attribués à Docker |
| Système d'exploitation | Windows 11 Famille |
| Exécution | Docker Desktop, moteur version 29.8.2 |
| Ressources Spark | 1 worker, 4 cœurs et 4 Go de mémoire |

La mémoire attribuée à Docker est la principale contrainte. Elle explique la limitation de Kafka à 768 Mo et l'usage d'un seul worker Spark.

### Environnement logiciel

Le {tab:logiciel} justifie les principaux choix techniques.

@tableau logiciel Environnement logiciel et justification des choix
@largeurs 4.4 4.2 7.4
| Outil | Rôle | Justification |
| Python et SQL | Langages | Communs à Spark, aux scripts et à la base |
| Apache Kafka 3.8.0 | Journal d'événements | Conservation et relecture des messages [@kafka] |
| Debezium 2.7 | Capture des changements | Lecture du journal PostgreSQL sans modifier l'application |
| Apache Spark 3.5.3 | Traitement en flux et par lots | Une même API pour les deux modes [@armbrust] |
| PostgreSQL 16 | Source et couche de service | Décodage logique [@pglogical], vues et gestion des rôles |
| RustFS (compatible S3) | Lac de données | Stockage objet local, accessible avec les clients S3 |
| pandas et PyArrow | Lecture des fichiers Parquet | Adaptés au programme de rejeu |
| Prometheus et Grafana | Supervision | Collecte de métriques [@prometheus] et visualisation |
| pgAdmin 8.14 | Administration de la base | Consultation des tables et des vues |
| Docker Compose | Déploiement | Démarrage reproductible de tous les services [@compose] |
| Git et GitHub | Gestion de versions | Suivi des évolutions du code |
| PlantUML et Matplotlib | Diagrammes et graphiques | Figures générées à partir de sources textuelles |
| Spark MLlib et MLflow | Modèle et suivi des essais | Choix de conception, intégration à finaliser |

## Mise en œuvre du pipeline

### Données utilisées

Les fichiers des taxis jaunes de janvier à mars 2024 contiennent 9 554 778 lignes. Le traitement par lots écarte les dates hors du mois, les zones hors référentiel, les montants nuls, négatifs ou supérieurs à 1 000 dollars, les distances supérieures à 200 miles et les doublons. Il conserve 9 437 175 courses, soit 98,8 % des lignes. Le {tab:volumes} récapitule les volumes obtenus.

@tableau volumes Volumes de données chargés
@largeurs 7.2 4.4 4.4
| Jeu de données | Emplacement | Volume |
| Courses brutes (3 fichiers) | Fichiers Parquet | 9 554 778 lignes |
| Courses nettoyées | `silver/trips` | 9 437 175 lignes |
| Demande horaire par zone | `zone_demand_history` | 240 830 lignes |
| Zones TLC | `ref.zones` | 265 lignes |
| Météo horaire | `ref.weather_hourly` | 2 184 lignes |
| Jours fériés de la période | `ref.holidays` | 5 lignes |
| Chauffeurs simulés | `ops.drivers` | 3 000 lignes |

Les courses et la météo sont réelles. La table des chauffeurs est en revanche entièrement simulée, faute de données publiques sur leur disponibilité.

### Flux des réservations

Le programme `replay_producer` trie les courses par heure de départ et les publie dans un topic de six partitions. Avec un facteur d'accélération de 3 600, une heure de courses est rejouée en une seconde. Chaque course reçoit un identifiant stable, calculé à partir du nom du fichier et de son rang. Un même événement publié deux fois porte donc le même identifiant, ce qui permet au traitement de l'écarter.

Le cœur du traitement en flux tient en quelques lignes :

```
agg = (keyed.withWatermark("pickup_ts", "2 hours")
       .dropDuplicates(["ride_id", "pickup_ts"])
       .groupBy(F.window("pickup_ts", "1 hour").alias("w"), "zone_key")
       .agg(F.count("*").alias("rides"),
            F.sum("total_amount").alias("revenue"),
            F.avg("fare").alias("avg_fare")))
```

Le mode de sortie `update` n'envoie que les fenêtres modifiées par le micro-lot. Associé à l'upsert, il fournit un résultat visible avant la fin de l'heure, corrigé à mesure que les courses arrivent.

### Flux des chauffeurs

La publication PostgreSQL ne porte que sur la table `ops.drivers`, et le compte de Debezium ne dispose que du droit de lecture sur cette table et du droit de réplication. Un premier instantané charge les 3 000 chauffeurs, puis seuls les changements sont transmis. Le simulateur produit jusqu'à 20 mises à jour par seconde.

### Protection des données personnelles

Des horaires et des lieux de trajet peuvent révéler le domicile ou les habitudes d'une personne. Le RGPD demande notamment de minimiser les données et de limiter leur conservation [@rgpd]. Le {tab:rgpd} présente les mesures appliquées.

@tableau rgpd Mesures de protection des données
@largeurs 4.2 7.6 4.2
| Principe | Mesure | Emplacement |
| Minimisation | Zones uniquement, aucune coordonnée GPS | Producteur Kafka |
| Exclusion à la source | Nom et téléphone jamais publiés | Connecteur Debezium |
| Pseudonymisation | SHA-256 salé de l'identifiant | `stream_drivers.py` |
| Accès selon le rôle | L'analyste ne lit que les agrégats, les vues et les références | `02_roles.sh` |
| Conservation dans Kafka | 7 jours pour les réservations | Configuration du topic |
| Conservation dans le lac | 90 jours pour la zone bronze | Règle de cycle de vie |
| Conservation en base | Purge après 90 jours, lancée à la demande | `retention.py` |

Nous avons vérifié que la règle de cycle de vie est bien enregistrée sur le lac. Il faut toutefois rester prudent : une donnée pseudonymisée demeure une donnée personnelle. Le nombre d'identifiants étant faible, quiconque connaîtrait le sel pourrait recalculer toutes les empreintes. Le sel doit donc être secret et différent de la valeur de développement.

## Principales interfaces graphiques

### Supervision du pipeline

Un exportateur développé en Python interroge Kafka, PostgreSQL, Spark et Debezium à chaque collecte. Si l'une des sources échoue, son indicateur passe à zéro et les autres mesures restent disponibles. La {fig:e_grafana_haut} présente la partie principale du tableau de bord Grafana pendant un rejeu.

@figure e_grafana_haut Supervision du pipeline dans Grafana 16

La première ligne donne l'état général : quatre sources joignables, un connecteur actif, un worker et 34 zones en tension au moment de la capture. Les courbes suivent ensuite le débit d'entrée de Kafka, le débit de Spark, la fraîcheur des tables et la durée des micro-lots. La fraîcheur de `driver_state` revient à zéro dès le démarrage du flux. Celle de `zone_demand_hourly` ne change pas, pour une raison analysée dans les résultats.

### État du cluster Spark

La {fig:e_spark_master} montre l'interface du cluster Spark.

Les deux applications de streaming s'exécutent en parallèle. Le job des réservations utilise deux cœurs et celui des chauffeurs un seul, ce qui laisse un cœur libre pour un rejeu ponctuel.

@figure e_spark_master Interface du cluster Spark 16

### Consultation des zones en tension

La {fig:e_pgadmin} présente la vue des zones en tension dans pgAdmin.

@figure e_pgadmin Zones en tension consultées dans pgAdmin 15.5

La vue rapproche la dernière heure de demande des chauffeurs disponibles. Lors de cette capture, 33 zones dépassaient le seuil. Ce nombre varie d'une capture à l'autre, car le simulateur déplace les chauffeurs en continu. La forte présence de Manhattan s'explique en partie par la simulation, qui répartit la plupart des chauffeurs uniformément entre les zones alors que la demande y est très concentrée.

### Exploration du lac de données

La {fig:e_lac} montre l'organisation du lac dans la console de RustFS.

Les dossiers bronze, silver et gold correspondent aux niveaux de raffinement des données. Le dossier `ref` contient les zones, et `checkpoints` les points de reprise qui permettent à Spark de redémarrer sans perdre sa position dans Kafka.

@figure e_lac Organisation du lac de données 14.5

### Tableau de bord décisionnel

Le tableau de bord destiné à l'exploitant est conçu mais n'est pas encore développé. La {fig:maquette} en présente la maquette.

L'écran réunit les cinq indicateurs définis au chapitre 2. Il se connectera avec le rôle `analyst`, qui ne donne accès à aucune donnée individuelle.

@figure maquette Maquette du tableau de bord décisionnel 14

[[À COMPLÉTER : captures du tableau de bord une fois développé, avec un commentaire de deux à trois lignes par écran.]]

## Résultats et validation

### Analyse de la demande

La {fig:g_demande_jour} présente l'évolution quotidienne de la demande sur le trimestre.

@figure g_demande_jour Nombre de courses par jour, de janvier à mars 2024 14.5

La demande moyenne est de 103 705 courses par jour. Elle varie de 66 580 courses le 7 janvier à 138 915 le 9 mars, avec un cycle hebdomadaire net et une hausse progressive en mars. La {fig:g_profil_horaire} détaille le comportement au cours de la journée.

@figure g_profil_horaire Profil horaire moyen de la demande 14.5

En semaine, la demande augmente rapidement à partir de 6 h et culmine à 18 h, avec 7 914 courses en moyenne. Le week-end, la reprise est plus tardive et la demande nocturne bien plus forte : 5 816 courses à minuit contre 1 753 en semaine. L'heure et le type de jour sont donc des variables indispensables au modèle. La {fig:g_top_zones} présente enfin la répartition géographique.

@figure g_top_zones Les dix zones de départ les plus demandées 14.5

Les dix premières zones concentrent 37,7 % des courses et les cinquante premières 95,8 %. Manhattan représente à lui seul 8 462 231 courses, soit 89,7 % du total. Les aéroports JFK et LaGuardia sont les seules zones extérieures à Manhattan dans ce classement.

### Cohérence entre le flux et le traitement par lots

Les deux traitements portant sur les mêmes courses, l'historique calculé par lots sert de référence pour contrôler le flux. Le {tab:coherence} et la {fig:g_flux_lots} présentent cette comparaison.

@tableau coherence Comparaison du flux et du traitement par lots
@largeurs 5.6 2.6 3.9 3.9
| Situation des fenêtres horaires | Heures | Courses (lots) | Courses (flux) |
| Complètes dans le flux | 1 745 | 7 491 235 | 7 491 545 |
| Partielles | 3 | 22 336 | 8 872 |
| Absentes du flux | 435 | 1 923 604 | 0 |
| Total | 2 183 | 9 437 175 | 7 500 417 |

@figure g_flux_lots Courses par jour selon le flux et selon le traitement par lots 14.5

Sur les 1 745 heures complètes, l'écart n'est que de 310 courses, soit environ 0,004 %. Il est cohérent avec les filtres supplémentaires du traitement par lots, qui écarte aussi les distances aberrantes, les durées négatives et certains doublons. La logique d'agrégation du flux est donc validée. Le total de 2 183 heures, au lieu de 2 184, correspond au passage à l'heure d'été du 10 mars.

Le flux présente en revanche deux interruptions. La première, de cinq heures le 4 janvier, correspond à la fin d'un premier essai limité à 300 000 événements. La seconde s'étend du 13 février au 2 mars. Nous avons recherché son origine dans le lac : la zone bronze contient environ 1,55 million d'événements datés du 14 au 29 février. Ces courses ont donc bien traversé Kafka et Spark, mais elles sont absentes de l'agrégat.

L'explication la plus cohérente est le filigrane. Plusieurs rejeux ont été publiés dans le même topic. Dès qu'un événement de mars est observé, le filigrane avance jusqu'à mars, et les courses de février qui arrivent ensuite sont considérées comme en retard. Nous avons reproduit ce comportement : lors d'un nouveau rejeu lancé depuis janvier, l'interface de Spark, présentée dans la {fig:e_spark_requete}, indique que les événements reçus sont écartés par le filigrane, et la table de demande n'est pas modifiée.

@figure e_spark_requete Statistiques de la requête de streaming pendant un second rejeu 12.5

La dernière ligne de la figure suit exactement la courbe des lignes reçues. Cette analyse apporte un enseignement pratique : un rejeu doit disposer de son propre point de reprise et d'un topic qui ne mélange pas plusieurs passages. Elle confirme aussi l'intérêt de la zone bronze, qui permet de recalculer les fenêtres manquantes.

### Démonstration du retraitement

Le changement de découpage a été testé sur les 300 000 premiers événements du journal. Le job a produit 562 lignes par arrondissement, dans la même table que les résultats par zone. La somme des courses est de 300 000 dans les deux découpages, sur la même période du 1er au 4 janvier. Aucune course n'a donc été perdue ni comptée deux fois lors du changement de logique.

### Performances mesurées

Le {tab:performances} présente les mesures relevées dans Prometheus pendant environ cinq minutes de rejeu, avec les deux jobs actifs et un facteur d'accélération de 3 600.

@tableau performances Performances mesurées pendant un rejeu
@largeurs 8.4 3.8 3.8
| Mesure | Moyenne | Maximum |
| Débit d'entrée de Kafka (courses) | 3 985 messages/s | – |
| Durée d'un micro-lot, demande par zone | 5,9 s | 23,8 s |
| Durée d'un micro-lot, zone bronze | 8,1 s | 14,8 s |
| Durée d'un micro-lot, chauffeurs | 3,7 s | 9,0 s |
| Retard de la capture des chauffeurs | 6,0 s | 11,6 s |

Le débit d'entrée est imposé par le producteur et ne constitue pas la limite du système. La capacité de traitement moyenne, de 5 126 lignes par seconde pour la demande et de 30 359 pour la zone bronze, reste supérieure au débit reçu. La durée moyenne des micro-lots de demande dépasse cependant l'intervalle visé de 5 secondes, ce qui montre que la machine approche de sa limite. Il faut aussi noter que, pendant cette mesure, les courses étaient écartées par le filigrane avant l'agrégation. Un nouvel essai sur un topic vierge sera nécessaire pour mesurer le coût complet.

### Prévision de la demande

Avant d'entraîner un modèle, nous avons mesuré des prévisions naïves sur la période de test, du 18 au 31 mars 2024. Elles couvrent 262 zones et 336 heures, soit 88 032 observations, pour une demande moyenne de 17,8 courses. Le {tab:ml} présente ces références et réserve la place du modèle.

@tableau ml Évaluation des prévisions sur la période de test
@largeurs 9 3.5 3.5
| Méthode | MAE | RMSE |
| Demande de l'heure précédente (H-1) | 4,86 | 15,86 |
| Demande de la veille à la même heure (H-24) | 5,62 | 21,10 |
| Moyenne des trois heures précédentes | 6,89 | 22,83 |
| Même heure, une semaine plus tôt (H-168) | 3,78 | 12,64 |
| Modèle GBT (Spark MLlib) | [[À COMPLÉTER]] | [[À COMPLÉTER]] |

La meilleure référence est la demande observée une semaine plus tôt, ce qui confirme l'importance du cycle hebdomadaire. Le modèle GBT n'apportera une valeur réelle que s'il descend sous une MAE de 3,78 courses et une RMSE de 12,64.

[[À COMPLÉTER : résultats du modèle GBT, hyperparamètres retenus, importance des variables, capture de MLflow et comparaison entre prévision et réalité.]]

### Limites

Les principales limites de la réalisation actuelle sont les suivantes :

- le modèle de prévision et le tableau de bord décisionnel ne sont pas encore développés,
- l'offre de chauffeurs est simulée, donc les zones en tension illustrent le calcul mais ne décrivent pas une situation réelle,
- le rejeu ne remonte pas au-delà des sept jours conservés dans Kafka,
- le journal de Kafka est écrit hors du volume Docker prévu, si bien que la recréation du conteneur l'effacerait,
- la plateforme repose sur une seule machine et les échanges avec Kafka ne sont pas chiffrés.

## Conclusion

La chaîne de données fonctionne de la source à la couche de service. Ses résultats concordent avec la référence sur toutes les fenêtres complètes, et ses écarts sont expliqués. Le modèle de prévision et le tableau de bord disposent d'une conception, de données prêtes et d'une référence chiffrée à dépasser.
