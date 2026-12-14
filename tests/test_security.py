"""
Phase 4: security checks on the running app.
"""

import re

from conftest import login


def token_from(page):
    return re.search(rb'name="csrf_token" value="([0-9a-f]+)"', page).group(1).decode()


def test_post_without_csrf_token_is_rejected(client, test_db):
    from app import app

    app.config["CSRF_ENABLED"] = True

    response = client.post("/login", data={"email": "a@test.com", "password": "x"})

    assert response.status_code == 302
    assert "/dashboard" not in response.headers["Location"]


def test_json_post_without_csrf_token_is_400(client):
    from app import app

    app.config["CSRF_ENABLED"] = True

    login(client, 1)

    response = client.post("/roadmap/item/1", json={"done": True})

    assert response.status_code == 400


def test_post_with_csrf_token_works(client, test_db):
    from app import app

    app.config["CSRF_ENABLED"] = True

    token = token_from(client.get("/login").data)

    response = client.post("/login", data={"email": "nobody@test.com", "password": "wrong", "csrf_token": token}, follow_redirects=True)

    assert b"Invalid Email or Password" in response.data


def test_login_rate_limit(client, test_db):
    for _ in range(10):
        client.post("/login", data={"email": "x@test.com", "password": "bad"})

    response = client.post("/login", data={"email": "x@test.com", "password": "bad"}, follow_redirects=True)

    assert b"Too many requests" in response.data


def test_register_password_policy(client, test_db):
    from security import reset_rate_limits

    response = client.post("/register", data={"fullname": "New User", "email": "new@test.com", "password": "short"}, follow_redirects=True)
    assert b"at least 8 characters" in response.data
    assert b'value="new@test.com"' in response.data and b'value="short"' not in response.data   # email kept, password not

    for weak, reason in (("12345678", b"uppercase"), ("abcdefgh", b"number"), ("Abcdefg1", b"special character"),
                         ("Password@123", b"too common"), ("Xy@91234", b"1234"), ("Newuser@97", b"your name or email")):
        reset_rate_limits()                    # registration allows 5 tries per 10 minutes
        page = client.post("/register", data={"fullname": "New User", "email": "newuser@test.com", "password": weak,
                                              "confirm_password": weak})
        assert page.status_code == 400 and reason in page.data, weak

    reset_rate_limits()
    mismatch = client.post("/register", data={"fullname": "New User", "email": "new2@test.com", "password": "Tr7#vLqp2z",
                                              "confirm_password": "Tr7#vLqp2y"})
    assert b"do not match" in mismatch.data

    from test_phase_routes import one          # none of the rejected passwords created an account
    created = one(test_db, "SELECT COUNT(*) AS n FROM users WHERE email IN ('new@test.com', 'newuser@test.com', 'new2@test.com')")
    assert created["n"] == 0


def test_register_and_login(client, test_db):
    client.post("/register", data={"fullname": "Real User", "email": "Real@Test.com", "password": "Tr7#vLqp2z",
                                   "confirm_password": "Tr7#vLqp2z"})

    response = client.post("/login", data={"email": "real@test.com", "password": "Tr7#vLqp2z"})

    assert response.headers["Location"].endswith("/dashboard")


def test_old_uploads_are_not_public(client):
    assert client.get("/static/uploads/any_resume.pdf").status_code == 404


def test_security_headers(client):
    response = client.get("/login")

    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "SAMEORIGIN"


def test_session_cookie_flags():
    from app import app

    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"


def test_protected_pages_require_login(client):
    for path in ["/dashboard", "/resumes", "/jobs", "/roadmap", "/history", "/assistant/1", "/report/jd/1.pdf"]:
        response = client.get(path)
        assert response.status_code == 302, path
        assert "/login" in response.headers["Location"]
