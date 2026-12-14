"""
"Forgot password": one-time reset links by email. Email sending is faked here.
"""

import re
from datetime import timedelta

import pytest
from werkzeug.security import generate_password_hash

from test_phase_routes import db, one


def _user(test_db, email, password="Old#Pass2026", name="Reset User"):
    connection = db(test_db)
    try:
        cursor = connection.cursor()
        cursor.execute("INSERT INTO users (full_name, email, password) VALUES (%s, %s, %s)",
                       (name, email, generate_password_hash(password)))
        connection.commit()
        return cursor.lastrowid
    finally:
        connection.close()


@pytest.fixture
def outbox(monkeypatch):
    """Catches the emails instead of sending them, and makes email 'available'."""

    from routes import password_reset

    sent = []
    monkeypatch.setattr(password_reset, "email_available", lambda: True)
    monkeypatch.setattr(password_reset, "send_email", lambda to, subject, text, html=None: sent.append(
        {"to": to, "subject": subject, "text": text, "html": html}) or True)
    return sent


def _link(mail):
    return re.search(r"(/reset-password/[A-Za-z0-9_-]+)", mail["text"]).group(1)


def test_full_reset_flow(client, test_db, outbox, monkeypatch):
    from security import reset_rate_limits

    monkeypatch.setenv("APP_URL", "https://ats.example.com")
    user = _user(test_db, "reset-flow@test.com")

    assert b"Forgot password?" in client.get("/login").data

    page = client.post("/forgot-password", data={"email": "Reset-Flow@test.com "})
    assert b"Check your email" in page.data and len(outbox) == 1
    mail = outbox[0]
    assert mail["to"] == "reset-flow@test.com" and "https://ats.example.com/reset-password/" in mail["text"]
    link = _link(mail)
    token = link.rsplit("/", 1)[1]

    # Only a hash of the secret is stored
    row = one(test_db, "SELECT token_hash FROM password_resets WHERE user_id = %s", (user,))
    assert row["token_hash"] != token and len(row["token_hash"]) == 64

    form = client.get(link)
    assert form.status_code == 200 and b"Set a new password" in form.data and form.headers["X-Robots-Tag"].startswith("noindex")

    weak = client.post(link, data={"password": "12345678", "confirm_password": "12345678"})
    assert b"Choose a stronger password" in weak.data
    same = client.post(link, data={"password": "Old#Pass2026", "confirm_password": "Old#Pass2026"})
    assert b"different from your old one" in same.data
    mismatch = client.post(link, data={"password": "New#Pass2027", "confirm_password": "New#Pass2028"})
    assert b"do not match" in mismatch.data

    done = client.post(link, data={"password": "New#Pass2027", "confirm_password": "New#Pass2027"})
    assert done.status_code == 302 and done.headers["Location"].endswith("/login")

    reset_rate_limits()
    assert client.post("/login", data={"email": "reset-flow@test.com", "password": "New#Pass2027"}).headers["Location"].endswith("/dashboard")
    client.get("/logout")
    assert client.post("/login", data={"email": "reset-flow@test.com", "password": "Old#Pass2026"}).headers["Location"].endswith("/login")

    # A link works only once
    again = client.get(link)
    assert again.status_code == 404 and b"This link does not work" in again.data


def test_same_answer_for_unknown_email_and_no_email_sent(client, test_db, outbox):
    known = _user(test_db, "known@test.com")

    unknown = client.post("/forgot-password", data={"email": "nobody@test.com"})
    assert b"Check your email" in unknown.data and outbox == []

    client.post("/forgot-password", data={"email": "known@test.com"})
    client.post("/forgot-password", data={"email": "known@test.com"})          # again within a minute: no second email
    assert len(outbox) == 1
    assert one(test_db, "SELECT COUNT(*) AS n FROM password_resets WHERE user_id = %s", (known,))["n"] == 1


def test_expired_and_wrong_links_do_not_work(client, test_db, outbox):
    user = _user(test_db, "expired@test.com")
    client.post("/forgot-password", data={"email": "expired@test.com"})
    link = _link(outbox[0])

    connection = db(test_db)
    try:
        cursor = connection.cursor()
        cursor.execute("UPDATE password_resets SET expires_at = expires_at - INTERVAL 31 MINUTE WHERE user_id = %s", (user,))
        connection.commit()
    finally:
        connection.close()

    assert client.get(link).status_code == 404
    assert client.post(link, data={"password": "New#Pass2027", "confirm_password": "New#Pass2027"}).status_code == 404
    assert client.get("/reset-password/not-a-real-token").status_code == 404
    assert client.get("/reset-password/" + "x" * 300).status_code == 404


def test_asking_again_cancels_the_older_link(client, test_db, outbox, monkeypatch):
    from routes import password_reset

    _user(test_db, "twice@test.com")
    client.post("/forgot-password", data={"email": "twice@test.com"})
    first = _link(outbox[0])

    # A minute later the user asks again
    real_now = password_reset._now
    monkeypatch.setattr(password_reset, "_now", lambda: real_now() + timedelta(seconds=90))
    client.post("/forgot-password", data={"email": "twice@test.com"})
    second = _link(outbox[1])

    assert first != second
    assert client.get(first).status_code == 404 and client.get(second).status_code == 200


def test_honest_message_when_email_is_not_set_up(client, monkeypatch):
    from routes import password_reset

    monkeypatch.setattr(password_reset, "email_available", lambda: False)
    page = client.get("/forgot-password")
    assert b"not available on this site yet" in page.data and b"Send reset link" not in page.data
    assert b"Check your email" not in client.post("/forgot-password", data={"email": "a@test.com"}).data


def test_email_name_is_escaped():
    from routes.password_reset import _email

    text, html = _email("<b>Riya</b>", "https://ats.example.com/reset-password/abc")
    assert "<b>Riya</b>" not in html and "&lt;b&gt;Riya&lt;/b&gt;" in html


def test_mailer_uses_brevo_over_https(monkeypatch):
    import json

    import mailer

    calls = []

    class Response:
        status = 201

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(request, timeout):
        calls.append(request)
        return Response()

    for key in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv("BREVO_API_KEY", raising=False)
    assert not mailer.email_available() and mailer.send_email("a@b.com", "s", "t") is False

    monkeypatch.setenv("BREVO_API_KEY", "key-123")
    monkeypatch.setenv("MAIL_FROM_EMAIL", "sender@example.com")
    monkeypatch.setattr(mailer.urllib.request, "urlopen", fake_urlopen)

    assert mailer.email_available() and mailer.send_email("to@example.com", "Subject", "Text", "<p>Html</p>")
    request = calls[0]
    body = json.loads(request.data)
    assert request.full_url == "https://api.brevo.com/v3/smtp/email" and request.get_header("Api-key") == "key-123"
    assert body["to"] == [{"email": "to@example.com"}] and body["sender"]["email"] == "sender@example.com"
    assert body["htmlContent"] == "<p>Html</p>" and body["textContent"] == "Text"
