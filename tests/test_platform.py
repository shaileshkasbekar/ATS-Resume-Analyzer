"""
AI Career Intelligence Platform modules (career-platform branch).
External services (AI, job APIs, GitHub) are always mocked here.
"""

import io
from datetime import date, timedelta

from conftest import PYTHON_FRESHER, login, make_pdf
from resume_parser import application_analytics, ats_lab, interview_sim


# ---------------- Module H: application analytics ----------------

def _app(status, days_ago=None, interview_in=None, version=None):
    today = date.today()
    return {"status": status, "company": "Acme", "job_title": "Dev",
            "applied_on": today - timedelta(days=days_ago) if days_ago is not None else None,
            "interview_on": today + timedelta(days=interview_in) if interview_in is not None else None,
            "created_at": None, "version_label": version}


def test_analytics_counts_rates_and_honest_insights():
    rows = [_app("applied", 20, version="v1"), _app("applied", 3, version="v2"), _app("interview", 10, 5, "v1"),
            _app("offer", 30, version="v1"), _app("rejected", 15, version="v2"), _app("saved")]

    a = application_analytics.compute(rows)

    assert a["total"] == 6 and a["submitted"] == 5
    assert a["awaiting_response"] == 2
    assert a["interview_rate"] == 40.0            # interview + offer of 5 submitted
    assert len(a["waiting_long"]) == 1            # only the 20-day one
    assert a["upcoming"][0]["status"] == "interview"
    assert {"label": "v1", "applications": 3, "interviews": 2} in a["versions"]
    assert any("not that one version caused" in n for n in a["insights"])


def test_analytics_small_numbers_are_flagged_and_empty_is_safe():
    assert "not meaningful" in " ".join(application_analytics.compute([_app("applied", 1)])["insights"])
    assert application_analytics.compute([])["interview_rate"] is None


def test_analytics_page(client, test_db):
    login(client, 1)
    client.post("/applications/new", data={"company": "Acme", "job_title": "Backend Dev", "status": "applied",
                                           "applied_on": str(date.today())})
    page = client.get("/applications/analytics").data.decode()
    assert "Application analytics" in page and "Awaiting response" in page


# ---------------- Module F: ATS compatibility lab ----------------

def test_ats_lab_finds_missing_contact_and_passes_good_parts():
    report = ats_lab.analyze_file("r.pdf", make_pdf(PYTHON_FRESHER))

    areas_ok = {f["area"] for f in report["passed"]}
    assert "Layout" in areas_ok and "Contact" in areas_ok
    assert "skills" in report["stats"]["sections"]
    assert report["disclaimer"]


def test_ats_lab_confirms_problems_in_a_weak_resume():
    report = ats_lab.analyze_file("r.pdf", make_pdf("Sam Lee\nI like coding.\nWorked at shop 2019 - 2021 and Jan 2022"))

    confirmed = " ".join(f["text"] for f in report["confirmed"])
    assert "No email" in confirmed and "Only" in confirmed
    assert any(f["area"] == "Dates" for f in report["potential"])      # mixed formats


def test_ats_lab_page_rejects_fake_files_and_reports_real_ones(client, test_db):
    login(client, 1)
    bad = client.post("/ats-lab", data={"resume": (io.BytesIO(b"not a pdf"), "r.pdf")}, content_type="multipart/form-data")
    assert bad.status_code == 302

    ok = client.post("/ats-lab", data={"resume": (io.BytesIO(make_pdf(PYTHON_FRESHER)), "r.pdf")},
                     content_type="multipart/form-data")
    assert b"Confirmed issues" in ok.data and b"Looks fine" in ok.data


# ---------------- Module B: interview simulator ----------------

ANSWER = "I built a Flask API with MySQL, wrote tests with pytest and deployed it on Railway for real users."


def test_interview_session_flow_without_ai(client):
    login(client, 1)

    assert client.get("/interview-sim").status_code == 200
    start = client.post("/interview-sim/start", data={"kind": "technical", "role": "Backend Developer"})
    assert start.status_code == 302
    url = start.headers["Location"]

    page = client.get(url).get_data(as_text=True)
    assert "Question 1 of" in page and 'data-dictate="answer"' in page

    short = client.post(url + "/answer", data={"answer": "short"})
    assert short.status_code == 302

    for _ in range(interview_sim.QUESTIONS_PER_SESSION):
        client.post(url + "/answer", data={"answer": ANSWER})

    page = client.get(url).get_data(as_text=True)
    assert "Your interview report" in page
    assert "Submit answer" not in page

    # Another user cannot open or delete it.
    login(client, 2)
    assert client.get(url).status_code == 404
    assert client.post(url + "/answer", data={"answer": ANSWER}).status_code == 404


def test_interview_questions_do_not_repeat_without_ai(no_ai):
    history = []
    for _ in range(interview_sim.QUESTIONS_PER_SESSION):
        q = interview_sim.next_question("hr", None, None, "", history, use_ai=False)
        assert q["question"] not in [h["question"] for h in history]
        history.append({"question": q["question"], "answer": ANSWER})


def test_final_report_math():
    def turn(q, score):
        return {"question": q, "feedback": {"scores": {c: score for c in
                ("relevance", "correctness", "clarity", "completeness", "examples")}}}

    report = interview_sim.final_report([turn("A", 80), turn("B", 40)])

    assert report["answered"] == 2 and report["overall"] == 60
    assert report["criteria"]["clarity"] == 60
    assert report["weak_topics"] == [{"question": "B", "score": 40}]
    assert interview_sim.final_report([])["overall"] is None


def test_company_prep_separates_verified_from_practice(client):
    login(client, 1)

    no_jd = client.post("/company-prep", data={"company": "Acme", "role": "Developer"}).get_data(as_text=True)
    assert "No job description given" in no_jd

    jd = ("We are hiring a Python Developer. Required skills: Python, SQL, Flask, Git. "
          "Nice to have: Docker and AWS. 0-2 years of experience. Bachelor's degree in Computer Science.")
    page = client.post("/company-prep", data={"company": "Acme", "role": "Developer", "job_description": jd}).get_data(as_text=True)
    assert "Verified" in page and "Python" in page
    assert "Standard practice set" in page   # no AI in tests, so nothing is labelled as AI output


# ---------------- Shared helpers for the API-backed modules ----------------

import json as _json

from conftest import PYTHON_JD
from test_phase_routes import add_version, one


PYTHON_POSTING = PYTHON_JD + "\nWe use Python, Flask, MySQL, Docker, Git and AWS every day. REST APIs and Linux are a plus."
JAVA_POSTING = ("Senior Java Developer. Required: Java, Spring Boot, Kubernetes, Microservices and Kafka. "
                "5+ years of experience building distributed systems in production. Nice to have: AWS and Terraform.")


def _fake_remotive(monkeypatch, jobs=None, fail=False):
    from resume_parser import job_sources

    calls = []

    def fake(query):
        calls.append(query)
        if fail:
            raise job_sources.urllib.error.URLError("offline")
        return jobs if jobs is not None else [
            {"source": "remotive", "external_id": "101", "title": "Junior Python Developer", "company": "Acme",
             "location": "Worldwide", "employment_type": "full time", "description": PYTHON_POSTING,
             "url": "https://remotive.com/remote-jobs/101", "published_at": "2026-12-01"},
            {"source": "remotive", "external_id": "102", "title": "Senior Java Developer", "company": "",
             "location": "", "employment_type": "", "description": JAVA_POSTING,
             "url": "https://remotive.com/remote-jobs/102", "published_at": ""},
            {"source": "remotive", "external_id": "103", "title": "Short posting", "company": "X",
             "location": "", "employment_type": "", "description": "Apply now.", "url": "", "published_at": ""},
        ]

    monkeypatch.setitem(job_sources.FETCHERS, "remotive", fake)
    monkeypatch.delenv("ADZUNA_APP_ID", raising=False)
    return calls


# ---------------- Module A: job discovery ----------------

def test_remotive_and_adzuna_are_normalised(monkeypatch):
    from resume_parser import job_sources

    monkeypatch.setattr(job_sources, "_get_json", lambda url: {"jobs": [
        {"id": 7, "title": "Backend Dev", "company_name": "Acme", "candidate_required_location": "India",
         "job_type": "full_time", "description": "<p>Python &amp; Flask</p>", "url": "https://r/7",
         "publication_date": "2026-11-30T10:00:00"}]})
    job = job_sources.fetch_remotive("backend")[0]
    assert job["description"] == "Python & Flask" and job["employment_type"] == "full time"
    assert job["published_at"] == "2026-11-30"

    monkeypatch.setattr(job_sources, "_get_json", lambda url: {"results": [
        {"id": "9", "title": "<strong>Data</strong> Analyst", "company": {"display_name": "Beta"},
         "location": {"display_name": "Pune"}, "description": "SQL", "redirect_url": "https://a/9", "created": "bad"}]})
    job = job_sources.fetch_adzuna("data")[0]
    assert job["title"] == "Data Analyst" and job["location"] == "Pune" and job["published_at"] == ""

    monkeypatch.delenv("ADZUNA_APP_ID", raising=False)
    assert job_sources.sources() == ["remotive"]
    monkeypatch.setenv("ADZUNA_APP_ID", "x")
    monkeypatch.setenv("ADZUNA_APP_KEY", "y")
    assert job_sources.sources() == ["remotive", "adzuna"]


def test_discover_ranks_real_postings_and_caches(client, test_db, monkeypatch):
    calls = _fake_remotive(monkeypatch)
    login(client, 1)
    version_id = add_version(client, test_db, "Discover CV")

    page = client.post("/discover", data={"query": "Python Developer", "resume_source": f"v:{version_id}"}).get_data(as_text=True)

    assert "Junior Python Developer" in page and "% match" in page
    assert "Company not provided" in page            # missing API fields are shown as not provided
    assert "without enough skills" in page          # the 'Apply now.' posting is counted, not hidden
    assert page.index("Junior Python Developer") < page.index("Senior Java Developer")

    client.post("/discover", data={"query": "python developer"})
    assert calls == ["python developer"]             # second search came from the cache


def test_discover_failure_shows_no_fake_jobs(client, monkeypatch):
    _fake_remotive(monkeypatch, fail=True)
    login(client, 1)

    page = client.post("/discover", data={"query": "nothing here zz"}).get_data(as_text=True)

    assert "could not be reached" in page and "No postings found" in page


def test_save_posting_to_jobs_and_tracker(client, test_db, monkeypatch):
    _fake_remotive(monkeypatch)
    login(client, 1)
    client.post("/discover", data={"query": "save test"})
    posting = one(test_db, "SELECT posting_id FROM job_postings WHERE external_id = '101'")

    response = client.post(f"/discover/{posting['posting_id']}/save", data={"track": "1"})
    assert response.status_code == 302

    job = one(test_db, "SELECT * FROM saved_jobs WHERE title = 'Junior Python Developer' AND user_id = 1 ORDER BY job_id DESC LIMIT 1")
    assert "remotive.com/remote-jobs/101" in job["description"]
    assert _json.loads(job["requirements"])["mandatory_skills"]
    app_row = one(test_db, "SELECT * FROM applications WHERE saved_job_id = %s", (job["job_id"],))
    assert app_row["user_id"] == 1 and app_row["status"] == "saved"

    assert client.post("/discover/999999/save").status_code == 404


# ---------------- Module C: skill demand ----------------

def test_skill_demand_counts_levels_and_priority():
    from resume_parser.job_discovery import skill_demand

    postings = [{"title": "Dev", "description": PYTHON_POSTING}] * 3 + [{"title": "Dev", "description": JAVA_POSTING}]
    result = skill_demand(postings, "Skills: Python\nPROJECTS\nBuilt an API with Python", previous=None)

    by = {s["skill"]: s for s in result["skills"]}
    assert result["total"] == 4 and result["small_sample"]
    assert by["Python"]["count"] == 3 and by["Python"]["share"] == 75 and by["Python"]["level"] == "high"
    assert by["Python"]["priority"] == "done"
    assert by["Docker"]["evidence"] == "missing" and by["Docker"]["priority"] == "high"
    assert by["Java"]["trend"] is None                                  # no earlier snapshot, no trend

    trend = skill_demand(postings, previous={"python": 0.40, "docker": 0.75})
    by = {s["skill"]: s for s in trend["skills"]}
    assert by["Python"]["trend"] == "up" and by["Docker"]["trend"] == "steady" and by["Java"]["trend"] == "new"
    assert by["Python"]["evidence"] is None                             # no resume, no evidence claims


def test_skill_demand_page_saves_snapshot(client, test_db, monkeypatch):
    _fake_remotive(monkeypatch)
    login(client, 1)

    page = client.post("/skill-demand", data={"query": "demand test"}).get_data(as_text=True)

    assert "postings for" in page and "not the whole job market" in page
    row = one(test_db, "SELECT * FROM skill_demand_snapshots WHERE search_query = 'demand test' AND skill = 'Python'")
    assert row["postings_total"] == 2 and row["postings_with_skill"] == 1


# ---------------- Module E: GitHub portfolio ----------------

def _fake_github(monkeypatch, remaining=50):
    import base64

    from resume_parser import github_portfolio as gp

    readme = base64.b64encode(("# Expense API\nA Flask and MySQL REST API with Docker. " * 10).encode()).decode()

    def fake_get(path, params=None):
        if path == "/users/riya":
            return {"login": "riya", "name": "Riya", "html_url": "https://github.com/riya", "public_repos": 3}, remaining
        if path == "/users/riya/repos":
            return [
                {"name": "expense-api", "html_url": "https://github.com/riya/expense-api", "description": "Expense tracker",
                 "language": "Python", "stargazers_count": 3, "topics": ["flask"], "pushed_at": "2026-11-01T00:00:00Z"},
                {"name": "notes", "html_url": "https://github.com/riya/notes", "description": None,
                 "language": "JavaScript", "stargazers_count": 0, "topics": [], "pushed_at": "2025-01-01T00:00:00Z"},
                {"name": "forked-lib", "fork": True},
            ], remaining
        if path.endswith("/languages"):
            return ({"Python": 100} if "expense" in path else {"JavaScript": 50}), remaining
        if path == "/repos/riya/expense-api/readme":
            return {"encoding": "base64", "content": readme}, remaining
        raise gp.GitHubError("GitHub user or repository not found.")

    monkeypatch.setattr(gp, "_get", fake_get)


def test_github_analysis_is_honest(monkeypatch):
    from resume_parser import github_portfolio as gp

    _fake_github(monkeypatch)
    result = gp.analyze(gp.fetch_profile("riya"), PYTHON_FRESHER, ["Python", "Flask", "Kubernetes"])

    repos = {r["name"]: r for r in result["repos"]}
    assert result["forks_skipped"] == 1 and set(repos) == {"expense-api", "notes"}
    assert "Flask" in repos["expense-api"]["skills"] and not any("README" in p for p in repos["expense-api"]["problems"])
    assert any("No README" in p for p in repos["notes"]["problems"])
    assert result["missing_for_target"] == ["Kubernetes"]
    assert result["showcase"][0] == "expense-api"
    claims = {c["skill"]: c["status"] for c in result["claims"]}
    assert claims["Flask"] == "seen" and claims["Git"] == "not_seen"
    assert "does not mean" in result["disclaimer"]

    assert not gp.valid_username("bad name!") and gp.valid_username("riya-s")


def test_github_rate_limit_skips_extra_calls(monkeypatch):
    from resume_parser import github_portfolio as gp

    _fake_github(monkeypatch, remaining=2)
    profile = gp.fetch_profile("riya")

    assert profile["rate_limited"] and all(r["readme"] == "" for r in profile["repos"])


def test_github_page_saves_and_remembers(client, test_db, monkeypatch):
    _fake_github(monkeypatch)
    login(client, 1)

    assert client.post("/github", data={"username": "bad name!"}).status_code == 302
    client.post("/github", data={"username": "@riya"})

    page = client.get("/github").get_data(as_text=True)
    assert "expense-api" in page and "Public repositories only" in page
    assert one(test_db, "SELECT username FROM github_profiles WHERE user_id = 1")["username"] == "riya"
    assert one(test_db, "SELECT mem_value FROM agent_memory WHERE user_id = 1 AND mem_key = 'github_username'")["mem_value"] == "riya"

    login(client, 2)
    assert "expense-api" not in client.get("/github").get_data(as_text=True)


# ---------------- New agents and tools ----------------

def test_new_agents_are_only_planned_when_asked():
    from agents import graph, specialists

    assert graph.keyword_plan("hello") == specialists.ORDER
    assert "job_market" in graph.keyword_plan("find job openings for a python developer")
    assert "career_mentor" in graph.keyword_plan("how am i doing, mentor me")
    for name in specialists.EXTRA:
        assert set(specialists.SPECIALISTS[name]["tools"]) <= set(__import__("agents.tools", fromlist=["TOOLS"]).TOOLS)


def test_market_and_mentor_tools(client, test_db, monkeypatch):
    from agents import tools

    _fake_remotive(monkeypatch)
    ctx = tools.AgentContext(1, PYTHON_FRESHER, use_ai=False)

    ok, _, jobs = tools.execute(ctx, "discover_jobs", {"query": "agent tool test"})
    assert ok and jobs["top_matches"][0]["title"] == "Junior Python Developer"

    ok, _, demand = tools.execute(ctx, "skill_demand", {"query": "agent tool test"})
    assert ok and demand["postings_counted"] == 2 and "not the whole market" in demand["note"]

    for name in ("get_interview_history", "get_github_summary", "get_roadmap_progress"):
        ok, text, _ = tools.execute(ctx, name, {})
        assert ok, text


def test_every_new_page_renders_and_needs_login(client):
    pages = ["/ats-lab", "/interview-sim", "/company-prep", "/github", "/discover", "/skill-demand",
             "/applications/analytics", "/agent"]

    for url in pages:
        assert client.get(url).status_code == 302, url          # not logged in -> login page

    login(client, 1)
    for url in pages:
        response = client.get(url)
        assert response.status_code == 200, url
        assert 'href="/discover"' in response.get_data(as_text=True)   # new sidebar links

    assert "Job Market Agent" in client.get("/agent").get_data(as_text=True)
