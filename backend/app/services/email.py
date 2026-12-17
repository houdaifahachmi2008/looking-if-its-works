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
    "ops_alert": {"en": ("[AutoCheck AI {environment}] Alert: {key}", "{message}\n\nSee the admin panel (Errors) and Sentry for details.")},
    "account_exists": {"en": ("AutoCheck AI: sign-up attempt with your address", "Someone tried to create a new AutoCheck AI account with this e-mail address, which already has an account. If this was you, log in or reset your password: {link}. If not, you can ignore this message."),
                       "nl": ("AutoCheck AI: registratiepoging met uw adres", "Iemand probeerde een nieuw AutoCheck AI-account aan te maken met dit e-mailadres, dat al een account heeft. Was u dat? Log in of stel uw wachtwoord opnieuw in: {link}. Zo niet, dan mag u dit bericht negeren."),
                       "fr": ("AutoCheck AI : tentative d'inscription avec votre adresse", "Quelqu'un a tenté de créer un nouveau compte AutoCheck AI avec cette adresse e-mail, qui possède déjà un compte. Si c'était vous, connectez-vous ou réinitialisez votre mot de passe : {link}. Sinon, ignorez ce message.")},
    "account_locked": {"en": ("AutoCheck AI: login temporarily blocked", "There were too many failed login attempts on your account, so logging in is blocked for 15 minutes. You can unblock it now by resetting your password: {link}. If these attempts were not yours, please also inform your administrator."),
                       "nl": ("AutoCheck AI: aanmelden tijdelijk geblokkeerd", "Er waren te veel mislukte aanmeldpogingen op uw account; aanmelden is 15 minuten geblokkeerd. U kunt het meteen deblokkeren door uw wachtwoord opnieuw in te stellen: {link}. Waren deze pogingen niet van u, verwittig dan ook uw beheerder."),
                       "fr": ("AutoCheck AI : connexion temporairement bloquée", "Trop de tentatives de connexion ont échoué sur votre compte ; la connexion est bloquée pendant 15 minutes. Vous pouvez la débloquer immédiatement en réinitialisant votre mot de passe : {link}. Si ces tentatives ne viennent pas de vous, prévenez aussi votre administrateur.")},
    "payment_failed": {"en": ("AutoCheck AI: payment failed", "We could not collect your AutoCheck AI subscription payment. Your account stays fully usable until {grace_until}; after that it becomes read-only until payment succeeds. Update your payment method: {link}"),
                       "nl": ("AutoCheck AI: betaling mislukt", "We konden de betaling van uw AutoCheck AI-abonnement niet innen. Uw account blijft volledig bruikbaar tot {grace_until}; daarna kunt u enkel nog raadplegen tot de betaling lukt. Werk uw betaalmethode bij: {link}"),
                       "fr": ("AutoCheck AI : échec du paiement", "Nous n'avons pas pu encaisser le paiement de votre abonnement AutoCheck AI. Votre compte reste pleinement utilisable jusqu'au {grace_until} ; ensuite il passe en lecture seule jusqu'au paiement. Mettez à jour votre moyen de paiement : {link}")},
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
