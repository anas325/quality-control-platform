@chapitre Présentation du cadre de projet
@objectifs Situer le projet dans son contexte, analyser les solutions existantes et leurs limites, puis justifier la solution proposée, la démarche de développement et le planning.

## Introduction

UrbanFlow est un projet académique, mené sans stage en entreprise. Ce chapitre ne comporte donc pas de présentation d'une société d'accueil. Nous y étudions la manière dont la demande de transport est suivie aujourd'hui, les limites de ces pratiques, puis la solution que nous proposons et l'organisation du travail.

## Étude de l'existant

### Description de l'existant

Dans une plateforme de VTC, deux informations guident le placement des chauffeurs : la demande, c'est-à-dire les réservations, et l'offre, c'est-à-dire les chauffeurs disponibles. Nous distinguons trois façons courantes d'exploiter ces informations.

La première repose sur l'expérience. Les chauffeurs et les régulateurs connaissent les gares, les aéroports et les heures de pointe, et se positionnent en conséquence. La deuxième repose sur des rapports périodiques : les courses de la veille ou du mois sont chargées dans une base, puis résumées par des requêtes. C'est aussi sous cette forme, un fichier Parquet par mois, que la TLC diffuse ses données [@tlc]. La troisième repose sur des systèmes de prévision en ligne. Moreira-Matias et ses coauteurs ont par exemple proposé une méthode qui prédit la répartition spatiale des passagers de taxi à un horizon de 30 minutes à partir de données en flux [@moreira].

Sur le plan de l'architecture, les systèmes qui combinent historique et temps réel suivent souvent le modèle Lambda. Les mêmes événements y sont traités deux fois : une couche par lots produit des résultats complets mais tardifs, une couche de vitesse produit des résultats rapides mais provisoires, et une couche de service fusionne les deux [@lin].

### Critique de l'existant

Ces approches présentent plusieurs insuffisances au regard de notre problématique :

- l'expérience individuelle ne se mesure pas, ne se partage pas et réagit mal à un événement inhabituel,
- les rapports périodiques arrivent trop tard pour déplacer un chauffeur au bon moment,
- la demande et l'offre sont souvent stockées dans des systèmes séparés, ce qui masque les zones où les chauffeurs manquent,
- l'architecture Lambda oblige à écrire et à maintenir deux fois la même logique, avec un risque de divergence entre les deux résultats [@kreps],
- la collecte de positions précises et d'identifiants de chauffeurs crée un risque pour la vie privée lorsqu'elle n'est pas encadrée dès la conception.

### Solution proposée

Nous avons comparé trois solutions possibles. Le {tab:solutions} en résume les avantages et les inconvénients.

@tableau solutions Comparaison des solutions envisagées
@largeurs 3.4 4.4 4.6 3.6
| Solution | Avantages | Inconvénients | Décision |
| Traitement par lots seul | Simple à développer, résultats complets | Aucune réaction en cours de journée | Écartée |
| Architecture Lambda | Résultats rapides et résultats complets | Deux codes à maintenir, fusion des vues | Écartée |
| Architecture Kappa | Un seul code de flux, retraitement par rejeu du journal | Rejeu limité par la rétention, état à gérer | Retenue |

Nous avons retenu l'architecture Kappa, proposée par Jay Kreps comme alternative à Lambda [@kreps]. Dans notre domaine, toutes les informations sont naturellement des événements : une course réservée, un chauffeur qui devient disponible. Un seul traitement en flux suffit donc, et une correction de la logique s'applique au passé en relisant le journal des événements. La {fig:archi_lambda_kappa} compare les deux architectures.

@figure archi_lambda_kappa Comparaison des architectures Lambda et Kappa 12

La figure montre que la branche par lots de Lambda disparaît dans Kappa au profit d'un journal rejouable. Ce choix a deux contreparties que nous assumons : le retraitement ne remonte pas au-delà de la durée de conservation des messages, et chaque rejeu consomme du disque, du réseau et du calcul en proportion de la taille du journal.

Un traitement par lots subsiste toutefois dans UrbanFlow. Il ne calcule pas une seconde version des indicateurs servis en direct : il constitue l'historique d'apprentissage du modèle à partir des fichiers mensuels, qui dépassent la rétention de Kafka.

L'originalité de notre travail tient à la combinaison de plusieurs éléments dans une même plateforme reproductible :

- un flux de réservations et une capture des changements en base de données (CDC) rapprochés dans un indicateur unique de tension par zone,
- une démonstration concrète du retraitement Kappa, par changement du découpage géographique,
- une protection des données intégrée à chaque étape, de la source jusqu'aux droits d'accès,
- une supervision complète du pipeline, qui permet d'expliquer ses écarts et pas seulement de les constater.

## Choix du modèle de développement

Le projet comporte une part importante d'exploration des données et une part importante d'ingénierie. Nous avons donc combiné deux démarches.

La méthode CRISP-DM structure le travail sur les données en six phases : compréhension du métier, compréhension des données, préparation, modélisation, évaluation et déploiement [@crisp]. Elle convient à notre sujet parce qu'elle prévoit des retours en arrière. Un problème de qualité découvert pendant la modélisation renvoie par exemple à la préparation. La {fig:crispdm} présente ce cycle.

Chaque phase est réalisée de manière itérative, dans un esprit agile : nous livrons d'abord un pipeline complet mais simple, puis nous l'enrichissons. La couche de données a ainsi été mise en place en premier, suivie des données de contexte (météo et jours fériés), puis de la supervision. Un modèle en cascade aurait été moins adapté, car il suppose des besoins figés, alors que la qualité réelle des données n'est connue qu'après leur chargement. Le {tab:crisp} relie les phases aux livrables du projet.

@figure crispdm Phases de la méthode CRISP-DM appliquée au projet 7.5

@tableau crisp Correspondance entre les phases CRISP-DM et les livrables
@largeurs 4.6 8.2 3.2
| Phase | Livrable dans UrbanFlow | État |
| Compréhension du métier | Problématique, indicateurs, besoins | Réalisé |
| Compréhension des données | Analyse des fichiers TLC et de la demande | Réalisé |
| Préparation des données | Jobs Spark, vue `v_demand_features` | Réalisé |
| Modélisation | Régression GBT avec Spark MLlib | Conçu |
| Évaluation | Références naïves, puis RMSE et MAE du modèle | Partiel |
| Déploiement | Conteneurs, supervision, tableau de bord | Partiel |

## Planning prévisionnel

Le projet s'étend de novembre 2026 à janvier 2027. Le {tab:planning} présente la répartition prévue des étapes, semaine par semaine.

@planning

Les étapes se recouvrent volontairement. Les tests commencent avant la fin de la réalisation, car chaque flux est vérifié dès sa mise en service, et le mois de janvier est réservé au modèle de prévision, au tableau de bord et à la validation finale.

## Conclusion

Ce chapitre a présenté le contexte du projet, les limites des pratiques actuelles et les raisons qui nous ont conduits à une architecture Kappa. Il a également fixé la démarche et le calendrier. Le chapitre suivant traduit cette orientation en besoins précis.
