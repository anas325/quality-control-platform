import json
import sys

import pandas as pd
import pytest
from creer_exemples import defectueux, propre

import valider as module
from valider import REGLES, valider

NOM = "yellow_tripdata_2024-01"


def echecs(verdict):
    return {r["id"] for r in verdict["resultats"] if not r["succes"]}


def test_au_moins_15_regles_et_six_dimensions():
    regles = json.loads(REGLES.read_text(encoding="utf-8"))
    assert len(regles) >= 15
    assert len({r["id"] for r in regles}) == len(regles)
    assert {r["dimension"] for r in regles} == {
        "completude", "unicite", "validite", "coherence", "exactitude", "actualite"}


def test_donnees_propres():
    v = valider(propre(), NOM)
    assert (v["status"], v["nb_echecs"], v["score_global"]) == ("OK", 0, 1.0)
    json.dumps(v)


def test_donnees_defectueuses():
    v = valider(defectueux(), NOM)
    assert v["status"] == "KO"
    assert echecs(v) == {"montant_vraisemblable", "total_superieur_au_tarif", "zone_depart_valide",
                         "arrivee_apres_depart", "course_unique"}
    assert v["scores_par_dimension"]["unicite"] == 0
    assert next(r for r in v["resultats"] if r["id"] == "zone_depart_valide")["nb_valeurs_inattendues"] == 500
    json.dumps(v)


@pytest.mark.parametrize("regle, colonne, valeur", [
    ("depart_rempli", "tpep_pickup_datetime", None),
    ("arrivee_remplie", "tpep_dropoff_datetime", None),
    ("zone_depart_remplie", "PULocationID", None),
    ("zone_arrivee_remplie", "DOLocationID", None),
    ("montant_rempli", "total_amount", None),
    ("passagers_remplis", "passenger_count", None),
    ("zone_arrivee_valide", "DOLocationID", 0),
    ("passagers_valides", "passenger_count", 50),
    ("distance_vraisemblable", "trip_distance", 500),
    ("duree_vraisemblable", "tpep_dropoff_datetime", pd.Timestamp("2024-03-01")),
])
def test_chaque_defaut_declenche_sa_regle(regle, colonne, valeur):
    df = propre(500)
    if valeur is None:
        df[colonne] = df[colonne].astype("object").where(df.index >= 100, None).astype(
            "datetime64[us]" if "datetime" in colonne else "float64")
    else:
        df.loc[:99, colonne] = valeur
    assert echecs(valider(df, NOM)) == {regle}


def test_course_d_un_autre_mois():
    df = propre(500)
    df.loc[:99, ["tpep_pickup_datetime", "tpep_dropoff_datetime"]] -= pd.Timedelta(days=365)
    assert echecs(valider(df, NOM)) == {"bon_mois"}


def test_avertissement_seul_reste_ok():
    df = propre(500)
    df["passenger_count"] = None
    v = valider(df, NOM)
    assert v["status"] == "OK" and v["score_global"] < 1


def test_mois_incomplet():
    df = propre(500).head(250)
    assert echecs(valider(df, NOM)) == {"mois_complet"}


def test_mois_devine_sans_nom_de_fichier():
    assert valider(propre(500))["status"] == "OK"


def test_colonne_absente_est_un_ko():
    v = valider(propre(500).drop(columns="PULocationID"), NOM)
    assert v["status"] == "KO"
    assert echecs(v) == {"colonnes_presentes", "zone_depart_remplie", "zone_depart_valide", "course_unique"}


def test_fichier_vide_est_un_ko():
    v = valider(propre(500).head(0), "courses")
    assert v["status"] == "KO" and "fichier_non_vide" in echecs(v)


def test_fichier_introuvable_est_une_erreur():
    v = valider("absent.parquet")
    assert v["status"] == "ERREUR" and "absent.parquet" in v["message"]


def test_le_dataframe_recu_n_est_pas_modifie():
    df = propre(500)
    copie = df.copy()
    valider(df, NOM)
    pd.testing.assert_frame_equal(df, copie)


def test_nouvelle_regle_sans_changer_le_code(tmp_path):
    regles = tmp_path / "regles.json"
    regles.write_text(json.dumps([{
        "id": "max_4", "description": "4 passagers maximum", "dimension": "validite", "severite": "bloquant",
        "regle": "expect_column_values_to_be_between",
        "parametres": {"column": "passenger_count", "max_value": 4}}]), encoding="utf-8")
    assert valider(propre(500), NOM, regles)["status"] == "KO"


@pytest.mark.parametrize("format_", ["parquet", "csv"])
def test_ligne_de_commande(tmp_path, monkeypatch, capsys, format_):
    fichier, sortie = tmp_path / f"{NOM}.{format_}", tmp_path / "r.json"
    df = defectueux(500)
    df.to_parquet(fichier) if format_ == "parquet" else df.to_csv(fichier, index=False)
    monkeypatch.setattr(sys.stdout, "reconfigure", lambda **k: None, raising=False)
    monkeypatch.setattr(sys, "argv", ["valider.py", str(fichier), "--sortie", str(sortie)])
    assert module.main() == 1
    assert json.loads(sortie.read_text(encoding="utf-8"))["status"] == "KO"
    assert "Une même course" in capsys.readouterr().out


def test_texte_dans_une_colonne_de_nombres_csv(tmp_path):
    df = propre(500)
    df["total_amount"] = df["total_amount"].astype(str)
    df.loc[0, "total_amount"] = "abc"
    fichier = tmp_path / f"{NOM}.csv"
    df.to_csv(fichier, index=False)
    assert echecs(valider(fichier)) == {"montant_rempli"}


def test_regle_impossible_a_executer_est_une_erreur():
    df = propre(500)
    df["total_amount"] = "abc"
    assert valider(df, NOM)["status"] == "ERREUR"
