"""Prévient par Slack et par e-mail. N'utilise que la bibliothèque standard de Python.

Slack  : QUALITE_SLACK_WEBHOOK
E-mail : QUALITE_SMTP_HOST, QUALITE_SMTP_PORT, QUALITE_SMTP_TLS (oui/non), QUALITE_SMTP_USER,
         QUALITE_SMTP_PASSWORD, QUALITE_MAIL_DE, QUALITE_MAIL_A (plusieurs adresses : séparées par des virgules)
Un canal sans réglage est ignoré.
"""
import json
import os
import smtplib
import urllib.request
from email.message import EmailMessage


def message_ko(verdict: dict) -> tuple[str, str]:
    """(titre, texte) d'une alerte KO, compréhensible par un non-développeur."""
    echecs = [r for r in verdict["resultats"] if not r["succes"]]
    bloquants = [r for r in echecs if r["severite"] == "bloquant"]
    avertissements = [r for r in echecs if r["severite"] != "bloquant"]
    lignes = [f"Le fichier {verdict['dataset']} n'est pas utilisable en l'état.", "", "Règles non respectées :"]
    lignes += [f"- {r['description']} ({r['nb_valeurs_inattendues']} lignes en défaut)" for r in bloquants]
    if avertissements:
        lignes += ["", "Avertissements :"]
        lignes += [f"- {r['description']} ({r['nb_valeurs_inattendues']} lignes)" for r in avertissements]
    if verdict.get("rapport_url"):
        lignes += ["", f"Rapport : {verdict['rapport_url']}"]
    return f"Qualité KO : {verdict['dataset']}", "\n".join(lignes)


def _slack(titre: str, texte: str) -> None:
    echappe = f"*{titre}*\n{texte}".replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    requete = urllib.request.Request(os.environ["QUALITE_SLACK_WEBHOOK"], data=json.dumps({"text": echappe}).encode(),
                                     headers={"Content-Type": "application/json"})
    urllib.request.urlopen(requete, timeout=15).close()


def _email(titre: str, texte: str) -> None:
    mail = EmailMessage()
    mail["Subject"], mail["From"] = titre, os.getenv("QUALITE_MAIL_DE", "qualite@urbanflow.local")
    mail["To"] = os.environ["QUALITE_MAIL_A"]
    mail.set_content(texte)
    with smtplib.SMTP(os.environ["QUALITE_SMTP_HOST"], int(os.getenv("QUALITE_SMTP_PORT") or 25), timeout=15) as smtp:
        if os.getenv("QUALITE_SMTP_TLS", "non").lower() == "oui":
            smtp.starttls()
        if os.getenv("QUALITE_SMTP_USER"):
            smtp.login(os.environ["QUALITE_SMTP_USER"], os.environ["QUALITE_SMTP_PASSWORD"])
        smtp.send_message(mail)


def envoyer(titre: str, texte: str) -> list[str]:
    """Envoie sur chaque canal réglé. Erreur seulement si aucun canal réglé ne marche."""
    canaux = []
    if os.getenv("QUALITE_SLACK_WEBHOOK"):
        canaux.append(("Slack", _slack))
    if os.getenv("QUALITE_SMTP_HOST") and os.getenv("QUALITE_MAIL_A"):
        canaux.append(("e-mail", _email))
    envoyes, pannes = [], []
    for nom, envoi in canaux:
        try:
            envoi(titre, texte)
            envoyes.append(nom)
        except Exception as e:   # sans l'adresse du webhook, qui est secrète
            pannes.append(f"{nom} ({type(e).__name__})")
    if pannes and not envoyes:
        raise RuntimeError(f"alerte non envoyée : {', '.join(pannes)}")
    if pannes:
        print(f"Canal en panne : {', '.join(pannes)}")
    return envoyes
