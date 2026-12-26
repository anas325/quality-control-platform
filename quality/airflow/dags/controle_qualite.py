"""Contrôle qualité des courses de taxi, chaque jour à 6 h.

chercher -> pour chaque fichier : controler -> enregistrer -> alerter -> autoriser

Sans paramètre : les fichiers de data/raw nouveaux ou modifiés depuis leur dernier contrôle.
Avec le paramètre « fichier » (bouton Trigger) : ce fichier seulement, même s'il est déjà contrôlé.
"""
import os
from datetime import datetime, timedelta

from airflow.sdk import Param, dag, task, task_group

PYTHON = "/opt/qualite/python/bin/python"   # Python séparé, avec Great Expectations


def prevenir_panne(context):
    """Appelée quand une tâche échoue après toutes ses tentatives."""
    from alertes import envoyer
    envoyer(f"Contrôle qualité en panne : {context['task_instance'].task_id}",
            f"Le contrôle n'a pas pu se terminer. Ce n'est pas un défaut des données.\n\n{context.get('exception')}")


@task.external_python(python=PYTHON, expect_airflow=False)
def chercher(fichier: str) -> list[str]:
    from pathlib import Path

    import historique

    historique.preparer()
    brut, exemples = Path("/data/raw"), Path("/opt/qualite/code/exemples")
    if fichier:
        trouves = [d / fichier for d in (brut, exemples) if Path(fichier).name == fichier and (d / fichier).is_file()]
        if not trouves:
            raise FileNotFoundError(f"{fichier} est absent de data/raw et de quality/exemples")
        return [str(trouves[0])]
    deja = historique.derniers_controles()
    nouveaux = [str(f) for f in sorted(brut.glob("*.parquet")) + sorted(brut.glob("*.csv"))
                if f.stat().st_mtime > deja.get(f.stem, 0)]
    print(f"{len(nouveaux)} fichier(s) à contrôler")
    return nouveaux


@task.external_python(python=PYTHON, expect_airflow=False)
def controler(fichier: str) -> dict:
    import os
    from pathlib import Path

    import historique
    import quarantaine
    from rapport import creer_rapport
    from valider import afficher, valider

    verdict = valider(fichier)
    afficher(verdict)
    if verdict["status"] == "ERREUR":
        historique.enregistrer(verdict)
        raise RuntimeError(verdict["message"])   # Airflow réessaie : c'est une panne, pas un défaut des données
    resultats = Path("/opt/qualite/resultats")
    colonnes = next((r for r in verdict["resultats"] if r["id"] == "colonnes_presentes"), None)
    # Sans toutes les colonnes, on ne peut pas trier les lignes : le fichier entier est refusé.
    bilan = quarantaine.enregistrer(fichier, resultats / "quarantaine") if not colonnes or colonnes["succes"] else None
    nom = f"{verdict['dataset']}_{verdict['executed_at'].replace(':', '')}.html"
    creer_rapport(verdict, resultats / "rapports" / nom, bilan)
    verdict["rapport_url"] = f"{os.environ['QUALITE_RAPPORTS_URL']}/{nom}"
    return {"verdict": verdict, "nb_quarantaine": bilan and bilan["nb_quarantaine"]}


@task.external_python(python=PYTHON, expect_airflow=False)
def enregistrer(controle: dict) -> dict:
    import historique

    historique.enregistrer(controle["verdict"], controle["nb_quarantaine"])
    return controle["verdict"]


@task.external_python(python=PYTHON, expect_airflow=False)
def alerter(verdict: dict) -> dict:
    import alertes
    import historique

    if verdict["status"] == "KO":   # un simple avertissement n'envoie rien
        envoyes = alertes.envoyer(*alertes.message_ko(verdict))
        print(f"Alerte envoyée : {', '.join(envoyes) or 'aucun canal réglé'}")
        if envoyes:
            historique.noter_alerte(verdict["run_id"])
    return {"dataset": verdict["dataset"], "status": verdict["status"], "nb_echecs": verdict["nb_echecs"]}


@task(retries=0, on_failure_callback=None)
def autoriser(resume: dict) -> None:
    """Tâche rouge si KO : une étape placée après ne se lancerait pas sur de mauvaises données."""
    if resume["status"] == "KO":
        raise ValueError(f"{resume['dataset']} : KO, {resume['nb_echecs']} règle(s) non respectée(s)")


@task_group
def traiter(fichier: str):
    autoriser(alerter(enregistrer(controler(fichier))))


@dag(
    dag_id="controle_qualite",
    schedule=os.getenv("QUALITE_PLANIFICATION", "0 6 * * *"),
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    max_active_tasks=1,   # un fichier à la fois : un mois de courses prend beaucoup de mémoire
    default_args={
        "retries": 2, "retry_delay": timedelta(minutes=1), "on_failure_callback": prevenir_panne,
        "weight_rule": "upstream",   # finir un fichier, alerte comprise, avant de commencer le suivant
    },
    params={"fichier": Param("", type="string", title="Fichier",
                             description="Exemple : defectueux_2024-01.parquet. Vide = tous les nouveaux fichiers.")},
    tags=["qualite"],
    doc_md=__doc__,
)
def controle_qualite():
    traiter.expand(fichier=chercher("{{ params.fichier }}"))


controle_qualite()
