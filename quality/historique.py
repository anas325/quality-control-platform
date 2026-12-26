"""Garde chaque contrôle dans PostgreSQL (schéma « quality »).

Connexion : variables PG_HOST, PG_PORT, PG_DB, PG_USER et PG_PASSWORD, comme le reste d'UrbanFlow.
"""
import os
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
import psycopg2
from psycopg2 import sql
from psycopg2.extras import Json, execute_values

SCHEMA = Path(__file__).with_name("schema.sql")
DETAILS = ("description", "regle", "tolerance", "exemples")


@contextmanager
def _curseur():
    """Un curseur ; tout est enregistré à la fin, ou rien en cas d'erreur."""
    conn = psycopg2.connect(
        host=os.getenv("PG_HOST", "localhost"), port=os.getenv("PG_PORT", "5432"),
        dbname=os.getenv("PG_DB", "urbanflow"), user=os.getenv("PG_USER", "urbanflow"),
        password=os.getenv("PG_PASSWORD", "urbanflow_dev"), connect_timeout=10)
    try:
        with conn, conn.cursor() as cur:
            yield cur
    finally:
        conn.close()


def preparer() -> None:
    """Crée les tables si elles n'existent pas."""
    with _curseur() as cur:
        cur.execute(SCHEMA.read_text(encoding="utf-8"))


def enregistrer(verdict: dict, nb_quarantaine: int | None = None) -> None:
    """Ajoute un contrôle et le détail de ses règles. Le même run_id n'est jamais enregistré deux fois."""
    v = verdict
    with _curseur() as cur:
        cur.execute("""INSERT INTO quality.executions (run_id, dataset, executed_at, status, score_global, nb_lignes,
                           nb_regles, nb_echecs, nb_quarantaine, rapport_url, message)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT (run_id) DO NOTHING RETURNING id""",
                    (v["run_id"], v["dataset"], v["executed_at"], v["status"], v.get("score_global"), v.get("nb_lignes"),
                     v.get("nb_regles"), v.get("nb_echecs"), nb_quarantaine, v.get("rapport_url"), v.get("message")))
        nouveau = cur.fetchone()
        if nouveau and v.get("resultats"):
            execute_values(cur, """INSERT INTO quality.resultats_regles (execution_id, regle, colonne, dimension,
                                       severite, succes, nb_valeurs_inattendues, details) VALUES %s""",
                           [(nouveau[0], r["id"], r["colonne"], r["dimension"], r["severite"], r["succes"],
                             r["nb_valeurs_inattendues"], Json({k: r[k] for k in DETAILS})) for r in v["resultats"]])


def noter_alerte(run_id: str) -> None:
    with _curseur() as cur:
        cur.execute("UPDATE quality.executions SET alerte_le = now() WHERE run_id = %s", (run_id,))


def derniers_controles() -> dict[str, float]:
    """Pour chaque jeu de données, la date (en secondes) du dernier contrôle terminé."""
    with _curseur() as cur:
        cur.execute("""SELECT dataset, extract(epoch FROM max(executed_at)) FROM quality.executions
                       WHERE status <> 'ERREUR' GROUP BY dataset""")
        return {nom: float(date) for nom, date in cur.fetchall()}


def lire_table(nom: str) -> pd.DataFrame:
    """Lit toute une table, notée « schema.table »."""
    with _curseur() as cur:
        cur.execute(sql.SQL("SELECT * FROM {}").format(sql.Identifier(*nom.split("."))))
        return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
