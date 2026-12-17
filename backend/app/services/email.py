"""Transactional email. SMTP when configured; otherwise messages are logged to the dev outbox (never silently 'sent')."""
import json
import logging
import smtplib
from email.message import EmailMessage
from pathlib import Path

from ..config import get_settings

log = logging.getLogger("autocheck.email")
OUTBOX: list[dict] = []  # in-memory copy for tests

TEMPLATES = {
    "verify_email": {"en": ("Confirm your email address", "Welcome to AutoCheck AI. Confirm your email address: {link}"),
                     "nl": ("Bevestig uw e-mailadres", "Welkom bij AutoCheck AI. Bevestig uw e-mailadres: {link}"),
                     "fr": ("Confirmez votre adresse e-mail", "Bienvenue sur AutoCheck AI. Confirmez votre adresse : {link}")},
    "reset_password": {"en": ("Reset your password", "Reset your AutoCheck AI password (valid for 1 hour): {link}"),
                       "nl": ("Wachtwoord opnieuw instellen", "Stel uw AutoCheck AI-wachtwoord opnieuw in (1 uur geldig): {link}"),
                       "fr": ("Réinitialisez votre mot de passe", "Réinitialisez votre mot de passe AutoCheck AI (valable 1 heure) : {link}")},
    "invitation": {"en": ("You have been invited to {org}", "You were invited to join {org} on AutoCheck AI: {link}"),
                   "nl": ("Uitnodiging voor {org}", "U bent uitgenodigd om lid te worden van {org} op AutoCheck AI: {link}"),
                   "fr": ("Invitation à rejoindre {org}", "Vous êtes invité à rejoindre {org} sur AutoCheck AI : {link}")},
}


def send(to: str, template: str, lang: str, **params) -> None:
    s = get_settings()
    subject, body = TEMPLATES[template].get(lang, TEMPLATES[template]["en"])
    subject, body = subject.format(**params), body.format(**params)
    OUTBOX.append({"to": to, "template": template, "subject": subject, "body": body, **params})
    if not s.smtp_host:
        if s.environment != "test":
            Path("dev_outbox.log").open("a").write(json.dumps({"to": to, "subject": subject, "body": body}) + "\n")
            log.warning("SMTP not configured – email written to dev_outbox.log: %s", subject)
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
    msg.set_content(body)
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
        smtp.starttls()
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)
