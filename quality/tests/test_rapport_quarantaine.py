import json
import sys

import pandas as pd
import pytest
from creer_exemples import defectueux, propre

import valider as module
from quarantaine import enregistrer, separer
from rapport import creer_rapport
from valider import valider

NOM = "yellow_tripdata_2024-01"


def test_donnees_propres_rien_a_ecarter():
    df = propre(500)
    valides, ecartees = separer(df, NOM)
    assert ecartees.empty
    pd.testing.assert_frame_equal(valides, df)


def test_defauts_ecartes_avec_leur_raison():
    df = defectueux(500)                      # 50 montants, 50 zones, 50 dates, 50 doublons
    valides, ecartees = separer(df, NOM)
    assert ecartees["raisons"].value_counts().to_dict() == {
        "montant_vraisemblable": 50, "zone_depart_valide": 50, "arrivee_apres_depart": 50, "course_unique": 50}
    assert len(valides) + len(ecartees) == len(df)
    assert list(valides.columns) == list(df.columns)
    v = valider(valides, NOM)
    assert not [r for r in v["resultats"] if r["nb_valeurs_inattendues"]]


def test_une_seule_ligne_en_defaut_est_ecartee_malgre_la_tolerance():
    df = propre(5000)
    df.loc[7, "total_amount"] = -1
    assert valider(df, NOM)["status"] == "OK"
    assert list(separer(df, NOM)[1].index) == [7]


def test_plusieurs_raisons_et_valeur_vide():
    df = propre(500)
    df.loc[3, "total_amount"] = None
    df.loc[3, "DOLocationID"] = 999
    assert separer(df, NOM)[1]["raisons"].tolist() == ["montant_rempli;zone_arrivee_valide"]


def test_avertissement_n_ecarte_rien():
    df = propre(500)
    df["passenger_count"] = None
    assert separer(df, NOM)[1].empty


def test_index_en_double_accepte():
    df = pd.concat([propre(500), defectueux(500).iloc[:1]])
    assert len(separer(df, NOM)[1]) == 1


def test_colonne_absente():
    with pytest.raises(ValueError, match="PULocationID"):
        separer(propre(500).drop(columns="PULocationID"), NOM)


def test_fichiers_ecrits(tmp_path):
    source = tmp_path / f"{NOM}.parquet"
    defectueux(500).to_parquet(source)
    bilan = enregistrer(source, tmp_path / "q")
    assert (bilan["nb_valides"], bilan["nb_quarantaine"]) == (350, 200)
    assert len(pd.read_parquet(tmp_path / "q" / f"{NOM}_valides.parquet")) == 350
    assert "raisons" in pd.read_parquet(tmp_path / "q" / f"{NOM}_quarantaine.parquet")


def test_rapport_ko_ok_et_erreur(tmp_path):
    ko = creer_rapport(valider(defectueux(500), NOM), tmp_path / "ko.html").read_text(encoding="utf-8")
    assert "<b>KO</b>" in ko and "Échec" in ko and "999" in ko
    ok = creer_rapport(valider(propre(500), NOM), tmp_path / "ok.html").read_text(encoding="utf-8")
    assert "<b>OK</b>" in ok and "Échec" not in ok
    erreur = creer_rapport(valider("absent.parquet"), tmp_path / "e.html").read_text(encoding="utf-8")
    assert "<b>ERREUR</b>" in erreur and "absent.parquet" in erreur


def test_rapport_echappe_le_html(tmp_path):
    v = valider(propre(500), "<script>x")
    assert "<script>" not in creer_rapport(v, tmp_path / "r.html").read_text(encoding="utf-8")


def test_ligne_de_commande_complete(tmp_path, monkeypatch, capsys):
    source, rapport, sortie = tmp_path / f"{NOM}.parquet", tmp_path / "r.html", tmp_path / "r.json"
    defectueux(500).to_parquet(source)
    monkeypatch.setattr(sys.stdout, "reconfigure", lambda **k: None, raising=False)
    monkeypatch.setattr(sys, "argv", ["valider.py", str(source), "--rapport", str(rapport),
                                      "--quarantaine", str(tmp_path / "q"), "--sortie", str(sortie)])
    assert module.main() == 1
    assert "200 mises à l'écart" in capsys.readouterr().out
    assert "Courses mises à l'écart" in rapport.read_text(encoding="utf-8")
    assert json.loads(sortie.read_text(encoding="utf-8"))["rapport_url"] == str(rapport)
