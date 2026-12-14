"""
Free hosting and Google Search: production server settings, files that survive a wiped
disk, and the search-engine tags on public and private pages.
"""

import os
import runpy

from conftest import login
from test_phase_routes import add_version, one


def test_gunicorn_is_sized_for_a_free_plan(monkeypatch):
    path = os.path.join(os.path.dirname(__file__), "..", "gunicorn.conf.py")

    monkeypatch.delenv("WEB_CONCURRENCY", raising=False)
    monkeypatch.delenv("GUNICORN_THREADS", raising=False)
    monkeypatch.setenv("PORT", "4321")
    conf = runpy.run_path(path)
    assert (conf["workers"], conf["threads"], conf["worker_class"], conf["bind"]) == (1, 4, "gthread", "0.0.0.0:4321")

    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    assert runpy.run_path(path)["workers"] == 2

    procfile = open(os.path.join(os.path.dirname(__file__), "..", "Procfile"), encoding="utf-8").read()
    assert "python -m database.setup && gunicorn wsgi:app" in procfile


def test_download_still_works_after_the_disk_is_wiped(client, test_db):
    login(client, 1)
    version_id = add_version(client, test_db, "Wiped disk v1")
    os.remove(one(test_db, "SELECT file_path FROM resume_versions WHERE version_id = %s", (version_id,))["file_path"])

    response = client.get(f"/resumes/{version_id}/file")

    assert response.status_code == 200 and response.data.startswith(b"%PDF")
    assert "Wiped" not in response.headers["Content-Disposition"]       # the original file name, as .pdf
    from resume_parser.document_reader import extract_text_from_bytes
    assert "Expense Tracker API" in extract_text_from_bytes("r.pdf", response.data)


def test_public_pages_have_search_tags(client, monkeypatch):
    monkeypatch.setenv("APP_URL", "https://ats.example.com")

    home = client.get("/").get_data(as_text=True)
    assert "<title>Free ATS Resume Checker &amp; Resume Analyzer Online | ATS Resume Analyzer</title>" in home
    assert '<link rel="canonical" href="https://ats.example.com/">' in home
    assert "resume builder" in home.lower() and 'name="viewport"' in home
    assert "noindex" not in home

    for path in ("/login", "/register"):
        page = client.get(path).get_data(as_text=True)
        assert f'<link rel="canonical" href="https://ats.example.com{path}">' in page
        assert page.count('name="description"') == 1 and "noindex" not in page


def test_private_and_shared_pages_are_kept_out_of_search(client, test_db):
    from test_phase_routes import run_job_match

    login(client, 1)
    assert 'content="noindex, nofollow"' in client.get("/dashboard").get_data(as_text=True)

    jd_id = run_job_match(client, test_db)
    client.post(f"/share/{jd_id}")
    token = one(test_db, "SELECT share_token FROM jd_results WHERE jd_result_id = %s", (jd_id,))["share_token"]

    with client.session_transaction() as session:
        session.clear()
    shared = client.get(f"/shared/{token}")
    assert shared.status_code == 200 and shared.headers["X-Robots-Tag"] == "noindex, nofollow"
    assert client.get("/no-such-page").headers["X-Robots-Tag"] == "noindex, nofollow"
    assert "X-Robots-Tag" not in client.get("/").headers


def test_cloud_database_connections_are_encrypted(monkeypatch):
    from config import mysql_connect_args
    from database.setup import for_tidb

    base = {"MYSQL_HOST": "localhost", "MYSQL_PORT": "3306", "MYSQL_USER": "root", "MYSQL_PASSWORD": "",
            "MYSQL_DATABASE": "app", "MYSQL_SSL": ""}
    assert "ssl_ca" not in mysql_connect_args(base)                       # local MySQL: no TLS

    tidb = mysql_connect_args({**base, "MYSQL_HOST": "gateway01.ap-southeast-1.prod.aws.tidbcloud.com"})
    assert tidb["ssl_verify_cert"] and tidb["ssl_verify_identity"] and os.path.exists(tidb["ssl_ca"])
    assert "database" not in mysql_connect_args(base, database=False)
    assert mysql_connect_args({**base, "MYSQL_SSL": "1"})["ssl_verify_cert"]

    assert for_tidb("CREATE TABLE t (id INT AUTO_INCREMENT PRIMARY KEY);") == \
        "CREATE TABLE t (id INT AUTO_INCREMENT PRIMARY KEY) AUTO_ID_CACHE=1"
    assert for_tidb("ALTER TABLE t ADD COLUMN x INT") == "ALTER TABLE t ADD COLUMN x INT"


def test_render_address_is_used_when_app_url_is_not_set(client, monkeypatch):
    monkeypatch.delenv("APP_URL", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://ats-resume-analyzer.onrender.com")

    assert '<link rel="canonical" href="https://ats-resume-analyzer.onrender.com/">' in client.get("/").get_data(as_text=True)
    assert "Sitemap: https://ats-resume-analyzer.onrender.com/sitemap.xml" in client.get("/robots.txt").get_data(as_text=True)


def test_render_blueprint_matches_the_app():
    text = open(os.path.join(os.path.dirname(__file__), "..", "render.yaml"), encoding="utf-8").read()

    for line in ("plan: free", "startCommand: python -m database.setup && gunicorn wsgi:app",
                 "healthCheckPath: /health", "key: MYSQL_URL", "key: GROQ_API_KEY", "generateValue: true"):
        assert line in text
    assert "sk-" not in text and "gsk_" not in text and "password" not in text.lower()     # no secrets in the file


def test_database_connections_are_reused_safely(client, test_db):
    from models import database
    from models.database import get_db_connection

    first = get_db_connection()
    raw = first._connection
    cursor = first.cursor()
    cursor.execute("SELECT COUNT(*) FROM users")
    cursor.fetchall()
    first.close()
    first.close()                                                # closing twice is harmless

    second = get_db_connection()
    assert second._connection is raw                             # the same connection, reused

    # A reused connection sees rows written by another connection (no old snapshot left behind)
    writer = get_db_connection()
    w = writer.cursor()
    w.execute("INSERT INTO users (full_name, email, password) VALUES ('Pool', 'pool@test.com', 'x')")
    writer.commit()
    writer.close()
    c = second.cursor()
    c.execute("SELECT COUNT(*) FROM users WHERE email = 'pool@test.com'")
    assert c.fetchone()[0] == 1
    second.close()

    # A broken idle connection is replaced, not handed out
    broken = get_db_connection()
    dead = broken._connection
    broken.close()
    dead.close()
    fresh = get_db_connection()
    assert fresh._connection is not dead and fresh.is_connected()
    fresh.close()

    database.close_all()


def test_public_guides_are_readable_and_in_the_sitemap(client, monkeypatch):
    from routes.public_guides import GUIDES

    monkeypatch.setenv("APP_URL", "https://ats.example.com")

    index = client.get("/guides")
    assert index.status_code == 200 and '<link rel="canonical" href="https://ats.example.com/guides">' in index.get_data(as_text=True)

    sitemap = client.get("/sitemap.xml").get_data(as_text=True)
    home = client.get("/").get_data(as_text=True)

    for g in GUIDES:
        page = client.get(f"/guides/{g['slug']}")
        html = page.get_data(as_text=True)
        assert page.status_code == 200 and "X-Robots-Tag" not in page.headers and "noindex" not in html
        assert f"<title>{g['title']} | ATS Resume Analyzer</title>" in html
        assert f'<link rel="canonical" href="https://ats.example.com/guides/{g["slug"]}">' in html
        assert '"@type": "Article"' in html and g["minutes"] >= 3
        assert f"<loc>https://ats.example.com/guides/{g['slug']}</loc><lastmod>{g['updated'].isoformat()}</lastmod>" in sitemap
        assert f'href="/guides/{g["slug"]}"' in home

    assert client.get("/guides/no-such-guide").status_code == 404
    assert "Allow: /guides" in client.get("/robots.txt").get_data(as_text=True)
    assert "ATS Analyzer<" not in home and "<strong>ATS Resume Analyzer</strong>" in home


def test_theme_switch_on_public_pages(client):
    for path in ("/", "/login", "/register", "/guides", "/guides/ats-friendly-resume"):
        assert "data-theme-toggle" in client.get(path).get_data(as_text=True), path
