"""Transforme le résultat de valider() en une page HTML lisible, sans connexion internet."""
import re
from html import escape
from pathlib import Path

DIMENSIONS = {"completude": "Complétude", "unicite": "Unicité", "validite": "Validité",
              "coherence": "Cohérence", "exactitude": "Exactitude", "actualite": "Actualité"}
PHRASES = {"OK": "Aucune règle bloquante n'échoue.",
           "KO": "Les données ne doivent pas être utilisées en l'état.",
           "ERREUR": "Le contrôle n'a pas pu se faire."}
STYLE = """
body{font:16px/1.5 system-ui,Segoe UI,Arial,sans-serif;color:#1d2733;background:#f5f6f8;margin:0}
main{max-width:900px;margin:auto;padding:24px 16px}h1{font-size:24px;margin:0 0 4px}h2{font-size:18px;margin:32px 0 8px}
.gris{color:#56616e}.verdict{padding:16px 20px;border-radius:8px;color:#fff;margin:16px 0}
.verdict b{font-size:28px;display:block}
.OK{background:#1b7a43}.KO{background:#b3261e}.ERREUR{background:#8a5300}
.table{overflow-x:auto}table{border-collapse:collapse;width:100%;background:#fff}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid #dde2e8;vertical-align:top}
th{font-size:14px;color:#56616e}
.n{text-align:right;white-space:nowrap}.e{font-weight:600;white-space:nowrap}.e-ok{color:#1b7a43}.e-ko{color:#b3261e}.e-av{color:#8a5300}
.table td{vertical-align:middle}.fond{background:#dde2e8;border-radius:4px;height:10px;min-width:120px}.barre{background:#2f5d9b;border-radius:4px;height:10px}
code{overflow-wrap:anywhere}@media print{body{background:#fff}.verdict{print-color-adjust:exact}}
"""


def _nombre(n: int) -> str:
    return f"{n:,}".replace(",", "\u202f")


def _part(part: float) -> str:
    """0.0121 -> 1,2 % ; une part très petite mais non nulle reste visible."""
    return "moins de 0,1 %" if 0 < part < 0.001 else f"{part * 100:.1f}".replace(".", ",").removesuffix(",0") + " %"


def _exemple(x) -> str:
    """Une valeur, ou plusieurs colonnes d'une même course, en texte court."""
    valeurs = x.values() if isinstance(x, dict) else x if isinstance(x, list) else [x]
    return " ; ".join(re.sub(r"(\d)T(\d\d:\d\d:\d\d)(\.0+)?$", r"\1 \2", "vide" if v is None else str(v)) for v in valeurs)


def _tableau(entetes: list[str], lignes: list[str]) -> str:
    return (f"<div class='table'><table><thead><tr>{''.join(map(_entete, entetes))}</tr></thead>"
            f"<tbody>{''.join(lignes)}</tbody></table></div>")


def _entete(texte: str) -> str:
    return f"<th class='n'>{texte}</th>" if texte in ("Score", "Courses", "Défauts", "Tolérance") else f"<th>{texte}</th>"


def _ligne_regle(r: dict, total: int) -> str:
    classe, etat = ("e-ok", "Respectée") if r["succes"] else (
        ("e-ko", "Échec") if r["severite"] == "bloquant" else ("e-av", "Avertissement"))
    n = r["nb_valeurs_inattendues"]
    defauts = f"{_nombre(n)}<br><span class='gris'>{_part(n / total)}</span>" if n and total else "0"
    exemples = ""
    if not r["succes"] and r["exemples"]:
        exemples = "<br><span class='gris'>Exemples : </span><code>" + escape(
            " | ".join(list(dict.fromkeys(map(_exemple, r["exemples"])))[:3])) + "</code>"
    return (f"<tr><td class='e {classe}'>{etat}</td><td>{escape(r['description'])}{exemples}</td>"
            f"<td>{DIMENSIONS.get(r['dimension'], escape(r['dimension']))}</td>"
            f"<td class='n'>{defauts}</td><td class='n'>{_part(r['tolerance'])}</td></tr>")


def _corps(v: dict, bilan: dict | None) -> str:
    if v["status"] == "ERREUR":
        return f"<p>{escape(v['message'])}</p>"
    ordre = sorted(v["resultats"], key=lambda r: (r["succes"], r["severite"] != "bloquant"))
    scores = [f"<tr><td>{DIMENSIONS.get(d, escape(d))}</td><td><div class='fond'><div class='barre' "
              f"style='width:{s * 100:.0f}%'></div></div></td><td class='n'>{_part(s)}</td></tr>"
              for d, s in sorted(v["scores_par_dimension"].items(), key=lambda x: x[1])]
    html = (f"<p>{_nombre(v['nb_lignes'])} lignes contrôlées. "
            f"{v['nb_regles'] - v['nb_echecs']} règles respectées sur {v['nb_regles']}.</p>"
            f"<h2>Règles respectées par dimension</h2>{_tableau(['Dimension', '', 'Score'], scores)}")
    if bilan:
        noms = {r["id"]: r["description"] for r in v["resultats"]}
        html += (f"<h2>Courses mises à l'écart</h2><p>{_nombre(bilan['nb_quarantaine'])} courses écartées, "
                 f"{_nombre(bilan['nb_valides'])} gardées. Une course peut avoir plusieurs raisons.</p>")
        if bilan["raisons"]:
            html += _tableau(["Règle non respectée", "Courses"], [
                f"<tr><td>{escape(noms.get(i, i))}</td><td class='n'>{_nombre(n)}</td></tr>"
                for i, n in bilan["raisons"].items()])
    return html + "<h2>Détail des règles</h2>" + _tableau(
        ["État", "Règle", "Dimension", "Défauts", "Tolérance"], [_ligne_regle(r, v["nb_lignes"]) for r in ordre])


def creer_rapport(verdict: dict, chemin, bilan: dict | None = None) -> Path:
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    nom, statut = escape(verdict["dataset"]), verdict["status"]
    chemin.write_text(
        f"<!DOCTYPE html><html lang='fr'><head><meta charset='utf-8'><title>Qualité : {nom}</title>"
        f"<meta name='viewport' content='width=device-width'><style>{STYLE}</style></head><body><main>"
        f"<h1>Rapport de qualité</h1><div class='gris'>{nom}, contrôlé le "
        f"{verdict['executed_at'].replace('T', ' à ').replace('Z', ' (UTC)')}</div>"
        f"<div class='verdict {statut}'><b>{statut}</b>{PHRASES[statut]}</div>"
        f"{_corps(verdict, bilan)}</main></body></html>", encoding="utf-8")
    return chemin
