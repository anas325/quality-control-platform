"""Contrat JSON, alertes, historique PostgreSQL.

Les tests PostgreSQL demandent une base de test vide : TEST_PG_HOST (et TEST_PG_PORT). Sinon ils sont ignorés.
"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import jsonschema
import pytest
from creer_exemples import defectueux, propre

import alertes
import historique
from valider import valider

NOM = "yellow_tripdata_2024-01"
CONTRAT = json.loads(Path(historique.__file__).with_name("contrat.schema.json").read_text(encoding="utf-8"))
avec_base = pytest.mark.skipif(not os.getenv("TEST_PG_HOST"), reason="pas de base de test")


def avec_vides():
    df = propre(500)
    df.loc[:99, ["passenger_count", "total_amount"]] = None
    return df


@pytest.mark.parametrize("source", [propre(500), defectueux(500), avec_vides(), "absent.parquet"])
def test_resultat_conforme_au_contrat_json(source):
    verdict = valider(source, NOM)
    jsonschema.validate(verdict, CONTRAT)
    json.dumps(verdict, allow_nan=False)


def test_message_ko_distingue_blocages_et_avertissements():
    titre, texte = alertes.message_ko({**valider(defectueux(500), NOM), "rapport_url": "http://localhost/r.html"})
    assert titre == f"Qualité KO : {NOM}"
    blocages, avertissements = texte.split("Avertissements :")
    assert "La zone de départ est un nombre entre 1 et 265 (50 lignes en défaut)" in blocages
    assert "au moins égal au tarif" in avertissements and "http://localhost/r.html" in avertissements


@pytest.fixture
def reglages(monkeypatch):
    for cle in list(os.environ):
        if cle.startswith("QUALITE_"):
            monkeypatch.delenv(cle)
    return monkeypatch


@pytest.fixture
def faux_slack():
    recus = []

    class Reponse(BaseHTTPRequestHandler):
        def do_POST(self):
            recus.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    serveur = HTTPServer(("127.0.0.1", 0), Reponse)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{serveur.server_port}", recus
    serveur.shutdown()


def test_alerte_sans_reglage_ne_fait_rien(reglages):
    assert alertes.envoyer("titre", "texte") == []


def test_alerte_slack(reglages, faux_slack):
    adresse, recus = faux_slack
    reglages.setenv("QUALITE_SLACK_WEBHOOK", adresse)
    assert alertes.envoyer("Titre", "a < b & c") == ["Slack"]
    assert recus == [{"text": "*Titre*\na &lt; b &amp; c"}]


def test_un_canal_en_panne_n_empeche_pas_l_autre(reglages, faux_slack):
    reglages.setenv("QUALITE_SLACK_WEBHOOK", faux_slack[0])
    reglages.setenv("QUALITE_SMTP_HOST", "127.0.0.1")
    reglages.setenv("QUALITE_SMTP_PORT", "1")
    reglages.setenv("QUALITE_MAIL_A", "a@exemple.fr")
    assert alertes.envoyer("t", "x") == ["Slack"]


def test_tous_les_canaux_en_panne_sans_reveler_le_webhook(reglages):
    reglages.setenv("QUALITE_SLACK_WEBHOOK", "http://127.0.0.1:1/secret")
    with pytest.raises(RuntimeError) as e:
        alertes.envoyer("t", "x")
    assert "Slack" in str(e.value) and "secret" not in str(e.value)


@pytest.fixture
def base(monkeypatch):
    for cle, valeur in {"HOST": os.environ["TEST_PG_HOST"], "PORT": os.getenv("TEST_PG_PORT", "5432"), "DB": "test",
                        "USER": "test", "PASSWORD": "test"}.items():
        monkeypatch.setenv(f"PG_{cle}", valeur)
    with historique._curseur() as cur:
        cur.execute("DROP SCHEMA IF EXISTS quality CASCADE")
    historique.preparer()
    historique.preparer()   # deux fois de suite sans erreur

    def lire(requete):
        with historique._curseur() as cur:
            cur.execute(requete)
            return cur.fetchall()
    return lire


@avec_base
def test_controle_enregistre_une_seule_fois(base):
    verdict = valider(defectueux(500), NOM)
    historique.enregistrer(verdict, 200)
    historique.enregistrer(verdict, 200)
    assert base("SELECT dataset, status, nb_echecs, nb_quarantaine FROM quality.executions") == [(NOM, "KO", 5, 200)]
    assert base("SELECT count(*), count(*) FILTER (WHERE NOT succes) FROM quality.resultats_regles") == [(19, 5)]


@avec_base
def test_erreur_technique_enregistree_mais_fichier_a_refaire(base):
    historique.enregistrer(valider("absent.parquet"))
    assert base("SELECT status, message LIKE '%absent.parquet%' FROM quality.executions") == [("ERREUR", True)]
    assert historique.derniers_controles() == {}


@avec_base
def test_alerte_notee(base):
    verdict = valider(defectueux(500), NOM)
    historique.enregistrer(verdict)
    historique.noter_alerte(verdict["run_id"])
    assert base("SELECT alerte_le IS NOT NULL FROM quality.executions") == [(True,)]
    assert list(historique.derniers_controles()) == [NOM]


@avec_base
def test_valider_une_table(base):
    regles = Path(historique.__file__).with_name("regles_demande.json")
    base("""DROP SCHEMA IF EXISTS serving CASCADE; CREATE SCHEMA serving;
            CREATE TABLE serving.zone_demand_history AS SELECT 1 + g % 265 AS zone_id, timestamp '2024-01-01' AS hour_start,
              3::bigint AS rides, 50.0::float8 AS revenue, 2.0::float8 AS avg_distance FROM generate_series(0, 264) g;
            SELECT 1""")
    verdict = valider("table:serving.zone_demand_history", regles_fichier=regles)
    assert (verdict["status"], verdict["nb_lignes"]) == ("OK", 265)
    base("UPDATE serving.zone_demand_history SET rides = 0 WHERE zone_id = 5; SELECT 1")
    verdict = valider("table:serving.zone_demand_history", regles_fichier=regles)
    assert [r["id"] for r in verdict["resultats"] if not r["succes"]] == ["courses_positives"]
