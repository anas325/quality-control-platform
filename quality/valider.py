"""Contrôle qualité des courses de taxi (fichiers TLC bruts, avant nettoyage) ou d'une table PostgreSQL.

    python quality/valider.py data/raw/yellow_tripdata_2024-01.parquet
    python quality/valider.py fichier.parquet --sortie resultat.json      résultat complet en JSON
    python quality/valider.py fichier.parquet --rapport rapport.html      rapport lisible
    python quality/valider.py fichier.parquet --quarantaine dossier       sépare bonnes et mauvaises lignes
    python quality/valider.py table:serving.zone_demand_history --regles quality/regles_demande.json

Code de sortie : 0 = OK, 1 = KO (données défectueuses), 2 = ERREUR (problème technique).
Les règles sont dans regles.json : on peut en ajouter une sans modifier ce fichier.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("GX_ANALYTICS_ENABLED", "false")   # aucune statistique envoyée à l'extérieur

import great_expectations as gx  # noqa: E402
import pandas as pd  # noqa: E402

REGLES = Path(__file__).with_name("regles.json")
DEPART, ARRIVEE = "tpep_pickup_datetime", "tpep_dropoff_datetime"
NOMBRES = {"PULocationID", "DOLocationID", "passenger_count", "trip_distance", "fare_amount", "total_amount"}
COLONNES_CALCULEES = {"duree_minutes": {DEPART, ARRIVEE}}


def charger(chemin) -> pd.DataFrame:
    """Lit un fichier .parquet ou .csv, ou une table PostgreSQL notée « table:schema.nom »."""
    if str(chemin).startswith("table:"):
        from historique import lire_table
        return lire_table(str(chemin).removeprefix("table:"))
    chemin = Path(chemin)
    if chemin.suffix.lower() == ".csv":
        df = pd.read_csv(chemin)
        for col in (DEPART, ARRIVEE):
            if col in df:
                df[col] = pd.to_datetime(df[col], errors="coerce")   # date illisible = valeur manquante
        for col in NOMBRES & set(df.columns):
            df[col] = pd.to_numeric(df[col], errors="coerce")        # texte à la place d'un nombre : idem
        return df
    return pd.read_parquet(chemin)


def _nom(source) -> str:
    source = str(source)
    return source.removeprefix("table:") if source.startswith("table:") else Path(source).stem


def _mois(df: pd.DataFrame, nom: str) -> pd.Period | None:
    """Mois attendu : celui du nom de fichier, sinon le mois le plus fréquent dans les données."""
    trouve = re.search(r"(\d{4})-(0[1-9]|1[0-2])", nom)
    if trouve:
        return pd.Period(trouve.group(0), "M")
    if DEPART not in df or df[DEPART].dropna().empty:
        return None
    return df[DEPART].dt.to_period("M").mode()[0]


def _parametres(regle: dict, mois: pd.Period | None) -> dict:
    """Remplace $debut_mois, $fin_mois et $dernier_jour par de vraies dates."""
    dates = {} if mois is None else {
        "$debut_mois": mois.start_time.to_pydatetime(),
        "$fin_mois": (mois + 1).start_time.to_pydatetime(),
        "$dernier_jour": (mois + 1).start_time.to_pydatetime() - pd.Timedelta(days=1).to_pytimedelta(),
    }
    return {k: dates.get(v, v) if isinstance(v, str) else v for k, v in regle["parametres"].items()}


def _colonnes(regle: dict) -> list[str]:
    p = regle["parametres"]
    return p.get("column_list") or [p[k] for k in ("column", "column_A", "column_B") if k in p]


def _classe_gx(nom: str):
    """expect_column_values_to_not_be_null -> gx.expectations.ExpectColumnValuesToNotBeNull"""
    return getattr(gx.expectations, "".join(mot.capitalize() for mot in nom.split("_")))


def _preparer(df: pd.DataFrame, nom: str) -> tuple[pd.DataFrame, pd.Period | None]:
    """Copie avec les colonnes calculées et un numéro de ligne unique, et mois attendu."""
    df = df.reset_index(drop=True)
    for col, sources in COLONNES_CALCULEES.items():
        if sources <= set(df.columns):
            df[col] = (df[ARRIVEE] - df[DEPART]).dt.total_seconds() / 60
    return df, _mois(df, nom)


def _executer(df: pd.DataFrame, regles: list[dict], mois, avec_lignes: bool = False) -> dict[str, dict]:
    """Résultat de chaque règle ; avec_lignes ajoute les numéros des lignes en défaut."""
    contexte = gx.get_context(mode="ephemeral")
    contexte.variables.progress_bars = {"globally": False}
    lot = (contexte.data_sources.add_pandas("taxis").add_dataframe_asset("courses")
           .add_batch_definition_whole_dataframe("tout").get_batch({"dataframe": df}))
    suite = gx.ExpectationSuite(name="courses", expectations=[
        _classe_gx(r["regle"])(**_parametres(r, mois), meta={"id": r["id"]}) for r in regles])
    sortie = {}
    format_ = {"result_format": "COMPLETE" if avec_lignes else "SUMMARY", "partial_unexpected_count": 5}
    for res in lot.validate(suite, result_format=format_).results:
        if res.exception_info and res.exception_info.get("raised_exception", _exception_imbriquee(res.exception_info)):
            raise RuntimeError(f"règle {res.expectation_config.meta['id']} : {res.exception_info}")
        sortie[res.expectation_config.meta["id"]] = {
            "succes": bool(res.success),
            "nb_valeurs_inattendues": int(res.result.get("unexpected_count") or 0),
            "exemples": json.loads(json.dumps(res.result.get("partial_unexpected_list") or [], default=str),
                                   parse_constant=lambda _: None),   # valeur vide (NaN) : interdite en JSON
        }
        if avec_lignes:
            sortie[res.expectation_config.meta["id"]]["lignes"] = res.result.get("unexpected_index_list") or []
    return sortie


def _exception_imbriquee(info: dict) -> bool:
    return any(isinstance(v, dict) and v.get("raised_exception") for v in info.values())


def _score(resultats: list[dict]) -> float:
    return round(sum(r["succes"] for r in resultats) / len(resultats), 2)


def valider(dataset, nom: str | None = None, regles_fichier=REGLES) -> dict:
    """Contrôle un DataFrame, un fichier ou une table (« table:schema.nom ») et renvoie le verdict.

    KO dès qu'une règle « bloquant » échoue ; un « avertissement » ne change que le score.
    """
    maintenant = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    nom = nom or ("courses" if isinstance(dataset, pd.DataFrame) else _nom(dataset))
    entete = {"run_id": f"{maintenant}_{nom}", "dataset": nom, "executed_at": maintenant}
    try:
        regles = json.loads(Path(regles_fichier).read_text(encoding="utf-8"))
        df, mois = _preparer(dataset if isinstance(dataset, pd.DataFrame) else charger(dataset), nom)
        # Une colonne absente ou un fichier sans date : la règle échoue, sans bloquer les autres.
        possibles = [r for r in regles if set(_colonnes(r)) <= set(df.columns)
                     and (mois is not None or "$" not in json.dumps(r["parametres"]))]
        mesures = _executer(df, possibles, mois)
    except Exception as e:  # problème technique : à distinguer d'un défaut de qualité
        return {**entete, "status": "ERREUR", "message": f"{type(e).__name__}: {e}"}

    resultats = []
    for r in regles:
        mesure = mesures.get(r["id"], {"succes": False, "nb_valeurs_inattendues": len(df), "exemples": []})
        resultats.append({"id": r["id"], "description": r["description"], "regle": r["regle"],
                          "colonne": ", ".join(_colonnes(r)) or None, "dimension": r["dimension"],
                          "severite": r["severite"],
                          "tolerance": round(1 - r["parametres"].get("mostly", 1), 4), **mesure})

    dimensions = sorted({r["dimension"] for r in resultats})
    ko = any(not r["succes"] and r["severite"] == "bloquant" for r in resultats)
    return {**entete, "status": "KO" if ko else "OK", "score_global": _score(resultats),
            "scores_par_dimension": {d: _score([r for r in resultats if r["dimension"] == d]) for d in dimensions},
            "nb_lignes": len(df), "nb_regles": len(resultats),
            "nb_echecs": sum(not r["succes"] for r in resultats),
            "resultats": resultats, "rapport_url": None}


def afficher(v: dict) -> None:
    print(f"\n{v['dataset']} : {v['status']}")
    if v["status"] == "ERREUR":
        print(v["message"])
        return
    print(f"{v['nb_lignes']} lignes, {v['nb_regles'] - v['nb_echecs']}/{v['nb_regles']} règles respectées\n")
    for r in v["resultats"]:
        marque = "OK" if r["succes"] else "KO" if r["severite"] == "bloquant" else "!!"
        detail = f"  ({r['nb_valeurs_inattendues']} lignes en défaut)" if r["nb_valeurs_inattendues"] else ""
        print(f"  [{marque}] {r['description']}{detail}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")   # accents corrects sous Windows
    ap = argparse.ArgumentParser(description="Contrôle la qualité d'un fichier de courses")
    ap.add_argument("fichier", help="fichier .parquet ou .csv, ou table:schema.nom")
    ap.add_argument("--regles", default=REGLES, help="autre fichier de règles")
    ap.add_argument("--sortie", help="enregistre le résultat complet en JSON")
    ap.add_argument("--rapport", help="crée un rapport HTML lisible")
    ap.add_argument("--quarantaine", metavar="DOSSIER", help="y range les bonnes et les mauvaises lignes")
    a = ap.parse_args()
    if a.quarantaine and a.fichier.startswith("table:"):
        ap.error("--quarantaine fonctionne seulement avec un fichier")
    verdict = valider(a.fichier, regles_fichier=a.regles)
    afficher(verdict)
    bilan = None
    if a.quarantaine and verdict["status"] != "ERREUR":
        from quarantaine import enregistrer
        bilan = enregistrer(a.fichier, a.quarantaine, a.regles)
        print(f"\n{bilan['nb_valides']} bonnes courses, {bilan['nb_quarantaine']} mises à l'écart dans {a.quarantaine}")
    if a.rapport:
        from rapport import creer_rapport
        verdict["rapport_url"] = str(creer_rapport(verdict, a.rapport, bilan))
        print(f"Rapport : {a.rapport}")
    if a.sortie:
        Path(a.sortie).write_text(json.dumps(verdict, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"OK": 0, "KO": 1, "ERREUR": 2}[verdict["status"]]


if __name__ == "__main__":
    sys.exit(main())
