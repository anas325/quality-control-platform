"""Met à l'écart les courses qui ne respectent pas une règle bloquante, avec la raison.

Une ligne en défaut est toujours écartée, même si le fichier entier est OK grâce à la tolérance.
Pour une course en double, la première est gardée. Les avertissements n'écartent aucune ligne.
"""
import json
from pathlib import Path

import pandas as pd

from valider import COLONNES_CALCULEES, REGLES, _colonnes, _executer, _preparer, charger

SANS_LIGNE = ("expect_table_", "expect_column_max_", "expect_column_min_")   # règles sur le fichier entier
DOUBLONS = "expect_compound_columns_to_be_unique"


def separer(df: pd.DataFrame, nom: str = "courses", regles_fichier=REGLES) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Renvoie (bonnes courses, courses écartées). Les écartées ont une colonne « raisons »."""
    regles = [r for r in json.loads(Path(regles_fichier).read_text(encoding="utf-8"))
              if r["severite"] == "bloquant" and not r["regle"].startswith(SANS_LIGNE)]
    df, mois = _preparer(df, nom)
    absentes = sorted({c for r in regles for c in _colonnes(r)} - set(df.columns))
    if absentes:
        raise ValueError(f"colonnes absentes : {', '.join(absentes)}")
    if mois is None:
        regles = [r for r in regles if "$" not in json.dumps(r["parametres"])]

    mesures = _executer(df, regles, mois, avec_lignes=True)
    raisons = pd.Series("", index=df.index, dtype="object")
    for r in regles:
        lignes = pd.Index(mesures[r["id"]]["lignes"])
        if r["regle"] == DOUBLONS and len(lignes):
            lignes = lignes[df.loc[lignes].duplicated(_colonnes(r), keep="first")]
        raisons.loc[lignes] += r["id"] + ";"

    df = df.drop(columns=list(COLONNES_CALCULEES), errors="ignore")
    mauvaises = raisons != ""
    return df[~mauvaises], df[mauvaises].assign(raisons=raisons[mauvaises].str.rstrip(";"))


def enregistrer(fichier, dossier, regles_fichier=REGLES) -> dict:
    """Sépare un fichier et écrit <nom>_valides.parquet et <nom>_quarantaine.parquet dans dossier."""
    fichier, dossier = Path(fichier), Path(dossier)
    valides, ecartees = separer(charger(fichier), fichier.stem, regles_fichier)
    dossier.mkdir(parents=True, exist_ok=True)
    valides.to_parquet(dossier / f"{fichier.stem}_valides.parquet", index=False)
    ecartees.to_parquet(dossier / f"{fichier.stem}_quarantaine.parquet", index=False)
    raisons = ecartees["raisons"].str.split(";").explode().value_counts()
    return {"nb_valides": len(valides), "nb_quarantaine": len(ecartees),
            "raisons": {k: int(v) for k, v in raisons.items()}}
