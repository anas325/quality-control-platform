@chapitre Spécification des besoins
@objectifs Définir ce que le système doit faire, les contraintes de qualité qu'il doit respecter, les acteurs qui l'utilisent et leurs interactions avec lui.

## Introduction

En l'absence d'entreprise cliente, les besoins ont été définis à partir du cahier des charges du projet. Nous distinguons les besoins fonctionnels, qui décrivent les services attendus, et les besoins non fonctionnels, qui fixent leurs conditions de qualité. Nous présentons ensuite les cas d'utilisation avec le langage UML.

## Spécification des besoins fonctionnels

### Collecte des données

#### Rejouer les réservations

Le système doit publier les courses historiques dans Kafka comme des réservations en direct. L'heure d'origine de chaque course est conservée et seule la cadence est accélérée, selon un facteur réglable.

#### Capturer l'état des chauffeurs

Tout changement de statut ou de zone dans la table des chauffeurs doit être transmis automatiquement, sans modifier l'application source.

#### Charger l'historique et le contexte

Le système doit charger plusieurs mois de courses, la table des zones, la météo horaire et les jours fériés.

### Traitement et retraitement

#### Calculer la demande en continu

Le système doit calculer, par zone et par heure, le nombre de courses, le chiffre d'affaires et le tarif moyen.

#### Rejouer le journal

Après un changement de logique, l'ingénieur doit pouvoir relire le journal depuis le début et obtenir une nouvelle version des résultats, sans effacer l'ancienne.

### Aide à la décision

#### Identifier les zones en tension

Le système doit comparer la demande la plus récente au nombre de chauffeurs disponibles et signaler les zones où le ratio dépasse un seuil fixé à trois courses par chauffeur.

#### Prévoir la demande

Le système doit estimer le nombre de courses par zone pour l'heure suivante, puis comparer cette prévision à la réalité.

#### Présenter les indicateurs

Le tableau de bord doit afficher la carte de la demande, les zones en tension, le temps d'attente estimé, le chiffre d'affaires par heure et la comparaison entre prévision et réalité.

### Exploitation

#### Superviser le pipeline

L'ingénieur doit suivre l'état des sources, les débits, les latences, la fraîcheur des tables et le retard de la capture des changements.

#### Gérer la durée de conservation

Les données doivent être supprimées après un délai défini pour chaque lieu de stockage.

## Spécification des besoins non fonctionnels

Les besoins non fonctionnels retenus sont les suivants :

- **performance** : les micro-lots de streaming sont déclenchés toutes les 5 secondes et doivent absorber le débit d'entrée sans accumuler de retard,
- **fiabilité** : une reprise après incident ne doit ni perdre ni compter deux fois une course, grâce aux points de reprise, au dédoublonnage et aux écritures idempotentes,
- **scalabilité** : le volume traité doit pouvoir augmenter par ajout de partitions Kafka et de ressources Spark, sans réécriture du code,
- **confidentialité** : les données personnelles sont minimisées, pseudonymisées et accessibles selon le rôle, conformément aux principes du RGPD [@rgpd],
- **observabilité** : une source en panne doit être visible sans interrompre la collecte des autres mesures,
- **reproductibilité** : l'ensemble doit démarrer sur un poste unique à partir d'une seule description de conteneurs,
- **ergonomie** : le tableau de bord doit rester lisible par un régulateur sans compétence technique.

## Présentation des cas d'utilisation

### Présentation des acteurs

Cinq acteurs interagissent avec le système :

- l'**exploitant**, ou régulateur VTC, consulte la demande, les zones en tension et les prévisions pour orienter les chauffeurs,
- l'**analyste de données** étudie l'historique, entraîne le modèle et évalue ses résultats,
- l'**ingénieur de données** charge les données, lance les rejeux, supervise le pipeline et applique la rétention,
- le **chauffeur** met à jour son statut et sa zone dans l'application source,
- la **source de réservations** est un acteur système, simulé dans notre projet par le programme `replay_producer`.

### Description des cas d'utilisation

Nous détaillons les quatre cas qui présentent des conditions ou des alternatives importantes. Les {tab:cu_tension}, {tab:cu_rejeu}, {tab:cu_statut} et {tab:cu_ml} en donnent la description textuelle.

@tableau cu_tension Description du cas d'utilisation « Identifier les zones en tension » pour l'exploitant
@fiche
| Cas n° | 1 |
| Acteur(s) | Exploitant |
| Objectif | Repérer les zones où la demande dépasse l'offre de chauffeurs |
| Pré-condition(s) | Les deux flux Spark sont actifs et l'exploitant est authentifié |
| Post-condition(s) | La liste des zones en tension est affichée, de la plus à la moins tendue |
| Scénario nominal | 1. L'exploitant ouvre la vue des zones en tension. 2. Le système sélectionne la fenêtre horaire la plus récente. 3. Il compte les chauffeurs disponibles par zone. 4. Il calcule le ratio et retient les zones au-dessus de 3 |
| Scénario alternatif | 3a. Aucun chauffeur n'est disponible : le système divise par 1 pour conserver un ratio défini |

@tableau cu_rejeu Description du cas d'utilisation « Rejouer le journal Kafka » pour l'ingénieur de données
@fiche
| Cas n° | 2 |
| Acteur(s) | Ingénieur de données |
| Objectif | Recalculer les indicateurs avec une nouvelle logique |
| Pré-condition(s) | Les événements concernés sont encore conservés dans Kafka |
| Post-condition(s) | Les nouveaux résultats coexistent avec les anciens dans la même table |
| Scénario nominal | 1. L'ingénieur choisit le découpage par arrondissement. 2. Il lance le job depuis le début du journal. 3. Le système crée un point de reprise distinct. 4. Il relit les événements et écrit les agrégats. 5. L'ingénieur compare les deux découpages |
| Scénario alternatif | 2a. Une partie du journal a expiré : le résultat ne couvre que la période encore disponible |

@tableau cu_statut Description du cas d'utilisation « Mettre à jour son statut » pour le chauffeur
@fiche
| Cas n° | 3 |
| Acteur(s) | Chauffeur |
| Objectif | Signaler sa disponibilité et sa zone |
| Pré-condition(s) | Le chauffeur existe dans la table `ops.drivers` |
| Post-condition(s) | L'état pseudonymisé du chauffeur est à jour dans la couche de service |
| Scénario nominal | 1. Le chauffeur change de statut. 2. PostgreSQL enregistre la modification. 3. Debezium la publie sans le nom ni le téléphone. 4. Spark remplace l'identifiant par un pseudonyme et met à jour l'état |
| Scénario alternatif | 1a. Le chauffeur est supprimé à la source : son état est supprimé de la couche de service |

@tableau cu_ml Description du cas d'utilisation « Entraîner et évaluer le modèle » pour l'analyste
@fiche
| Cas n° | 4 (à réaliser) |
| Acteur(s) | Analyste de données |
| Objectif | Obtenir un modèle qui prédit la demande de l'heure suivante |
| Pré-condition(s) | L'historique, la météo et les jours fériés sont chargés |
| Post-condition(s) | Le meilleur modèle et ses mesures sont enregistrés dans MLflow |
| Scénario nominal | 1. L'analyste lance l'entraînement. 2. Le système construit les variables. 3. Il sépare les périodes d'apprentissage, de validation et de test. 4. Il ajuste le modèle et enregistre RMSE et MAE |
| Scénario alternatif | 4a. Le modèle ne dépasse pas la référence naïve : il n'est pas publié |

### Diagramme des cas d'utilisation global

La {fig:usecase} regroupe les cas d'utilisation par acteur. Les cas marqués « à réaliser » sont conçus dans ce rapport, mais leur développement n'est pas terminé.

L'exploitant et l'analyste n'accèdent qu'à des données agrégées. Toute consultation passe par une authentification, tandis que le chauffeur et la source de réservations alimentent le système sans consulter ses résultats. L'identification des zones en tension étend la consultation de la demande, puisqu'elle y ajoute l'offre disponible.

@figure usecase Diagramme des cas d'utilisation global 15.5

## Conclusion

Nous avons défini les services attendus, leurs contraintes de qualité et les interactions entre les acteurs et le système. Ces éléments servent de base à la conception présentée dans le chapitre suivant.
