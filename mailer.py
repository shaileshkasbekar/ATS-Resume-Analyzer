"""
Sending email (used by "Forgot password").

Render's free plan blocks the usual email ports (25, 465, 587), so on the live site
email goes out through Brevo's HTTPS API instead. Locally, normal SMTP also works.

Settings (environment variables / .env):

    BREVO_API_KEY      Brevo API key (brevo.com -> SMTP & API -> API keys)
    MAIL_FROM_EMAIL    the sender address, verified in Brevo
    MAIL_FROM_NAME     optional, default "ATS Resume Analyzer"

    or SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD (and SMTP_FROM), as in tools/reminders.py

If neither is set, email_available() is False and the app says so instead of pretending.
"""

import json
import logging
import os
import smtplib
import urllib.error
import urllib.request
from email.message import EmailMessage
from email.utils import formataddr

log = logging.getLogger(__name__)

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def _brevo_ready():
    return bool(os.getenv("BREVO_API_KEY") and os.getenv("MAIL_FROM_EMAIL"))


def _smtp_ready():
    return all(os.getenv(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"))


def email_available():
    return _brevo_ready() or _smtp_ready()


def _sender():
    return os.getenv("MAIL_FROM_NAME") or "ATS Resume Analyzer", os.getenv("MAIL_FROM_EMAIL") or os.getenv("SMTP_USER", "")


def _send_brevo(to, subject, text, html):

    name, address = _sender()
    body = {"sender": {"name": name, "email": address}, "to": [{"email": to}],
            "subject": subject, "textContent": text, "htmlContent": html or f"<pre>{text}</pre>"}

    request = urllib.request.Request(BREVO_URL, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"api-key": os.getenv("BREVO_API_KEY"), "Content-Type": "application/json",
                                              "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return 200 <= response.status < 300
    except urllib.error.HTTPError as e:
        # The response says why (wrong key, sender not verified, ...); never log the key
        log.error("Brevo refused the email: HTTP %s %s", e.code, e.read()[:300].decode("utf-8", "replace"))
    except (urllib.error.URLError, TimeoutError) as e:
        log.error("Brevo could not be reached: %s", e)

    return False


def _send_smtp(to, subject, text, html):

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = os.getenv("SMTP_FROM") or formataddr(_sender())
    message["To"] = to
    message.set_content(text)
    if html:
        message.add_alternative(html, subtype="html")

    try:
        with smtplib.SMTP(os.getenv("SMTP_HOST"), int(os.getenv("SMTP_PORT", "587")), timeout=20) as smtp:
            smtp.starttls()
            smtp.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD"))
            smtp.send_message(message)
        return True
    except (smtplib.SMTPException, OSError) as e:
        log.error("SMTP email failed: %s", e)
        return False


def send_email(to, subject, text, html=None):
    """True if the email was handed to the email service."""

    if _brevo_ready():
        return _send_brevo(to, subject, text, html)

    if _smtp_ready():
        return _send_smtp(to, subject, text, html)

    log.warning("Email is not configured (BREVO_API_KEY / MAIL_FROM_EMAIL or SMTP_*); nothing was sent.")
    return False
