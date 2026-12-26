# Contrôle qualité des courses de taxi

Deux façons de l'utiliser :

- **à la main**, avec Python seulement (parties 1 à 3) ;
- **automatiquement**, avec Airflow, PostgreSQL, les alertes et Grafana dans Docker (partie 4).

`valider()` lit un fichier de courses, applique les 19 règles de `regles.json` et répond :

- **OK** : aucune règle bloquante n'échoue ;
- **KO** : au moins une règle bloquante échoue ;
- **ERREUR** : problème technique, par exemple un fichier introuvable.

## 1. Essayer à la main (PowerShell, depuis la racine du projet)

Il faut Python 3.11 ou plus récent.

```powershell
python -m venv quality/.venv
quality/.venv/Scripts/python -m pip install -r quality/requirements.txt

quality/.venv/Scripts/python quality/creer_exemples.py
quality/.venv/Scripts/python quality/valider.py quality/exemples/propre_2024-01.parquet
quality/.venv/Scripts/python quality/valider.py quality/exemples/defectueux_2024-01.parquet
```

Le premier fichier donne OK, le second KO. Sur les vraies données :

```powershell
python scripts/download_tlc.py
quality/.venv/Scripts/python quality/valider.py data/raw/yellow_tripdata_2024-01.parquet --sortie resultat.json
```

Pour le rapport lisible et la mise à l'écart des mauvaises courses :

```powershell
quality/.venv/Scripts/python quality/valider.py data/raw/yellow_tripdata_2024-01.parquet --rapport quality/resultats/rapport.html --quarantaine quality/resultats
```

Cette commande crée dans `quality/resultats/` :

- `rapport.html` : à ouvrir dans un navigateur ;
- `..._valides.parquet` : les bonnes courses ;
- `..._quarantaine.parquet` : les mauvaises, avec une colonne `raisons`.

Une course qui ne respecte pas une règle bloquante est écartée, même si le fichier est OK grâce à la tolérance.
Le fichier d'origine n'est jamais modifié.

Docker n'est pas nécessaire pour cette partie. Code de sortie : 0 = OK, 1 = KO, 2 = ERREUR.

Pour contrôler une table PostgreSQL au lieu d'un fichier (la base doit être démarrée) :

```powershell
quality/.venv/Scripts/python quality/valider.py table:serving.zone_demand_history --regles quality/regles_demande.json
```

## 2. Dans du code Python

```python
from valider import valider
verdict = valider("data/raw/yellow_tripdata_2024-01.parquet")   # ou un DataFrame pandas
print(verdict["status"], verdict["score_global"])
```

## 3. Ajouter une règle

Ajouter une ligne dans `regles.json`, sans toucher au code :

```json
{"id": "max_6_passagers", "description": "6 passagers maximum", "dimension": "validite", "severite": "avertissement",
 "regle": "expect_column_values_to_be_between", "parametres": {"column": "passenger_count", "max_value": 6}}
```

- `regle` : le nom d'une règle Great Expectations.
- `severite` : `bloquant` donne KO ; `avertissement` baisse seulement le score.
- `mostly` (dans `parametres`) : part minimale de lignes correctes. `0.95` accepte 5 % de défauts.

Essai sur les vraies courses de janvier 2024 (2 964 624 courses) : OK, 19 règles sur 19, en 26 secondes. 36 031 courses (1,2 %) vont en quarantaine. Les seuils
acceptent les défauts habituels de ce fichier, par exemple 1,2 % de montants hors limites.

## 4. La chaîne automatique

```
data/raw -> Airflow (chaque jour à 6 h UTC) -> valider() -> rapport HTML + quarantaine
                                                  |-> PostgreSQL -> Grafana
                                                  |-> alerte Slack / e-mail si KO
```

### Démarrer

Prévoir environ 10 Go de disque et 4 Go de mémoire libre pour Docker. Le premier démarrage télécharge les images.

```powershell
docker compose -f docker-compose.yml -f quality/docker-compose.yml up -d --build postgres airflow rapports mailpit grafana
```

| Page | Adresse |
|---|---|
| Airflow | http://localhost:8090 |
| Grafana, tableau *UrbanFlow qualité des données* | http://localhost:3000 (`admin` / `grafana_dev`) |
| E-mails d'alerte (fausse boîte de réception) | http://localhost:8025 |
| Rapports HTML | http://localhost:8088 |

Airflow contrôle seul les fichiers de `data/raw` nouveaux ou modifiés.

### Faire la démonstration d'un KO

1. Créer les exemples : `quality/.venv/Scripts/python quality/creer_exemples.py`.
2. Dans Airflow, ouvrir `controle_qualite`, cliquer sur **Trigger** et écrire `defectueux_2024-01.parquet` dans **Fichier**.
3. La dernière tâche, `autoriser`, devient rouge : c'est normal, les données sont refusées.
4. Regarder l'e-mail dans Mailpit, puis le verdict dans Grafana.

### Régler les alertes et l'heure

Écrire ces lignes dans un fichier `.env` à la racine (jamais envoyé sur Git), puis relancer la commande de démarrage :

```
QUALITE_SLACK_WEBHOOK=https://hooks.slack.com/services/...
QUALITE_PLANIFICATION=0 6 * * *
QUALITE_SMTP_HOST=smtp.exemple.fr
QUALITE_SMTP_PORT=587
QUALITE_SMTP_TLS=oui
QUALITE_SMTP_USER=...
QUALITE_SMTP_PASSWORD=...
QUALITE_MAIL_DE=...
QUALITE_MAIL_A=vous@exemple.fr,collegue@exemple.fr
```

Une panne technique (fichier illisible, base arrêtée) est différente d'un KO : Airflow réessaie 2 fois, puis envoie une
alerte « en panne ».

### Arrêter

```powershell
docker compose -f docker-compose.yml -f quality/docker-compose.yml stop
```

## Fichiers

| Fichier | Rôle |
|---|---|
| `regles.json` | Les règles |
| `valider.py` | Le moteur |
| `rapport.py` | Crée le rapport HTML |
| `quarantaine.py` | Sépare les bonnes et les mauvaises courses |
| `regles_demande.json` | Règles pour la table des résultats par zone et par heure |
| `contrat.schema.json` | Forme exacte du résultat JSON, vérifiée par les tests |
| `historique.py`, `schema.sql` | Enregistrent chaque contrôle dans PostgreSQL |
| `alertes.py` | Envoie les alertes Slack et e-mail |
| `airflow/` | Image Docker et DAG `controle_qualite` |
| `docker-compose.yml` | Ajoute Airflow, Mailpit et les rapports à ceux d'UrbanFlow |
| `../monitoring/grafana/dashboards/qualite.json` | Tableau de bord d'historique |
| `../monitoring/grafana/provisioning/datasources/qualite.yml` | Relie Grafana à PostgreSQL |
| `creer_exemples.py` | Crée un fichier propre et un fichier défectueux, fictifs |
| `tests/` | Tests : `quality/.venv/Scripts/python -m pytest quality/tests`. Ceux de PostgreSQL demandent une base de test, sinon ils sont ignorés |
| `requirements.txt` | Bibliothèques Python |
