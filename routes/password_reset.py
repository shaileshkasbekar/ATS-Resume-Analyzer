"""
"Forgot password": the user enters their email and receives a one-time link to set a new password.

Security:
- the same answer whether or not the email has an account (nobody can test who is registered);
- the link holds a random secret (secrets.token_urlsafe); only its SHA-256 hash is stored;
- a link works once and expires after RESET_MINUTES; asking again cancels the older links;
- at most one email per account per minute, plus a rate limit per visitor;
- the new password must pass password_rules.py.
"""

import hashlib
import html as html_lib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from flask import Blueprint, flash, redirect, render_template, request
from werkzeug.security import check_password_hash, generate_password_hash

from mailer import email_available, send_email
from models import repository
from models.repository import _execute, _query
from password_rules import RULES as PASSWORD_RULES, password_problems
from security import rate_limit

log = logging.getLogger(__name__)

password_reset = Blueprint("password_reset", __name__)

RESET_MINUTES = 30
RESEND_SECONDS = 60


def _now():
    # Naive UTC, the same clock for writing and checking (database time zones can differ)
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _ready():
    return repository.has_table("password_resets")


def _public_url():
    from app import site_url
    return site_url()


def _email(name, link):

    text = (f"Hello {name},\n\n"
            f"Someone (hopefully you) asked to reset the password of your ATS Resume Analyzer account.\n\n"
            f"Set a new password here (the link works once, for {RESET_MINUTES} minutes):\n{link}\n\n"
            f"If you did not ask for this, ignore this email: your password stays the same.\n")

    safe = html_lib.escape(name)
    html = (f"<p>Hello {safe},</p>"
            f"<p>Someone (hopefully you) asked to reset the password of your <strong>ATS Resume Analyzer</strong> account.</p>"
            f'<p><a href="{link}" style="display:inline-block;padding:10px 18px;background:#4f46e5;color:#ffffff;'
            f'border-radius:8px;text-decoration:none;font-weight:600">Set a new password</a></p>'
            f"<p>The link works once, for {RESET_MINUTES} minutes. If the button does not work, copy this address:<br>"
            f'<a href="{link}">{link}</a></p>'
            f"<p>If you did not ask for this, ignore this email: your password stays the same.</p>")

    return text, html


@password_reset.route("/forgot-password", methods=["GET", "POST"])
@rate_limit("forgot_password", 5, 900, "/forgot-password")
def forgot():

    available = email_available() and _ready()

    if request.method == "POST" and available:

        email = request.form.get("email", "").strip().lower()[:100]
        user = _query("SELECT user_id, full_name, email FROM users WHERE email = %s", (email,), one=True) if email else None

        if user:
            recent = _query("SELECT 1 FROM password_resets WHERE user_id = %s AND used_at IS NULL AND expires_at > %s",
                            (user["user_id"], _now() + timedelta(minutes=RESET_MINUTES) - timedelta(seconds=RESEND_SECONDS)),
                            one=True)

            if not recent:
                token = secrets.token_urlsafe(32)
                _execute("DELETE FROM password_resets WHERE user_id = %s AND used_at IS NULL", (user["user_id"],))
                _execute("INSERT INTO password_resets (user_id, token_hash, expires_at) VALUES (%s, %s, %s)",
                         (user["user_id"], _hash(token), _now() + timedelta(minutes=RESET_MINUTES)))

                text, html = _email((user["full_name"] or "there").split()[0], f"{_public_url()}/reset-password/{token}")

                if not send_email(user["email"], "Reset your ATS Resume Analyzer password", text, html):
                    log.error("The password reset email could not be sent (user %s).", user["user_id"])

        # The same answer for every email address
        return render_template("forgot_password.html", sent=True, email=email, available=True, minutes=RESET_MINUTES)

    return render_template("forgot_password.html", sent=False, email="", available=available, minutes=RESET_MINUTES)


def _valid_reset(token):

    if not token or len(token) > 200 or not _ready():
        return None

    return _query(
        "SELECT r.reset_id, r.user_id, u.email, u.full_name, u.password FROM password_resets r "
        "JOIN users u ON u.user_id = r.user_id "
        "WHERE r.token_hash = %s AND r.used_at IS NULL AND r.expires_at > %s",
        (_hash(token), _now()), one=True)


@password_reset.route("/reset-password/<token>", methods=["GET", "POST"])
@rate_limit("reset_password", 10, 900)
def reset(token):

    row = _valid_reset(token)

    if not row:
        return render_template("reset_password.html", valid=False, token="", password_rules=PASSWORD_RULES), 404

    if request.method == "POST":

        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        problems = password_problems(password, email=row["email"], name=row["full_name"])

        if problems:
            flash("Choose a stronger password: " + " ".join(problems), "danger")
        elif password != confirm:
            flash("The two passwords do not match.", "danger")
        elif check_password_hash(row["password"], password):
            flash("The new password must be different from your old one.", "danger")
        else:
            _execute("UPDATE users SET password = %s WHERE user_id = %s", (generate_password_hash(password), row["user_id"]))
            _execute("UPDATE password_resets SET used_at = %s WHERE reset_id = %s", (_now(), row["reset_id"]))
            _execute("DELETE FROM password_resets WHERE user_id = %s AND used_at IS NULL", (row["user_id"],))
            flash("Your password was changed. Log in with your new password.", "success")
            return redirect("/login")

    return render_template("reset_password.html", valid=True, token=token, password_rules=PASSWORD_RULES)
