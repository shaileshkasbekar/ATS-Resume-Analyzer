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
