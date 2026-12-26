"""Crée deux petits fichiers fictifs pour essayer valider() sans télécharger les vraies données.

    python quality/creer_exemples.py

quality/exemples/propre_2024-01.parquet       aucun défaut
quality/exemples/defectueux_2024-01.parquet   défauts ajoutés volontairement
"""
from pathlib import Path

import numpy as np
import pandas as pd

DOSSIER = Path(__file__).with_name("exemples")


def propre(n: int = 5000, graine: int = 1) -> pd.DataFrame:
    h = np.random.default_rng(graine)
    # Départs répartis sur tout janvier 2024, tous différents
    depart = pd.Timestamp("2024-01-01") + pd.to_timedelta(np.arange(n) * (31 * 86400 // n), unit="s")
    distance = h.uniform(0.5, 20, n).round(2)
    tarif = (3 + 2.5 * distance).round(2)
    return pd.DataFrame({
        "tpep_pickup_datetime": depart,
        "tpep_dropoff_datetime": depart + pd.to_timedelta((distance * 240).astype(int), unit="s"),
        "PULocationID": h.integers(1, 266, n), "DOLocationID": h.integers(1, 266, n),
        "passenger_count": h.integers(1, 6, n).astype(float), "trip_distance": distance,
        "fare_amount": tarif, "total_amount": (tarif + 4).round(2)})


def defectueux(n: int = 5000, graine: int = 1) -> pd.DataFrame:
    df = propre(n, graine)
    bloc = n // 10                                                    # 10 % des lignes par défaut
    df.loc[0:bloc - 1, "total_amount"] *= -1                          # montants négatifs
    df.loc[bloc:2 * bloc - 1, "PULocationID"] = 999                   # zones inconnues
    lignes = slice(2 * bloc, 3 * bloc - 1)                            # arrivée avant le départ
    df.loc[lignes, "tpep_dropoff_datetime"] = df.loc[lignes, "tpep_pickup_datetime"] - pd.Timedelta(minutes=5)
    return pd.concat([df, df.iloc[-bloc:]], ignore_index=True)        # courses en double


if __name__ == "__main__":
    DOSSIER.mkdir(exist_ok=True)
    for nom, df in (("propre", propre()), ("defectueux", defectueux())):
        chemin = DOSSIER / f"{nom}_2024-01.parquet"
        df.to_parquet(chemin)
        print(f"{chemin} : {len(df)} courses")
