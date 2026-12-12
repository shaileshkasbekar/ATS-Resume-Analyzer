"""
UX improvements: journey navigation, tools guide, journey checklist, and Update Resume with AI.
The AI is always faked here.
"""

from conftest import PYTHON_FRESHER, login
from test_phase_routes import add_version, one


def _new_user(test_db, email):
    from test_phase_routes import db
    connection = db(test_db)
    try:
        cursor = connection.cursor()
        cursor.execute("INSERT INTO users (full_name, email, password) VALUES ('New', %s, 'x')", (email,))
        connection.commit()
        return cursor.lastrowid
    finally:
        connection.close()


# ---------------- Navigation ----------------

def test_active_sidebar_item():
    from navigation import STAGES, active_url

    assert active_url("/resumes") == "/resumes"
    assert active_url("/resumes/update") == "/resumes/update"
    assert active_url("/resumes/update/done/3") == "/resumes/update"
    assert active_url("/resumes/compare") == "/resumes"
    assert active_url("/applications/analytics") == "/applications/analytics"
    assert active_url("/applications/5/edit") == "/applications"
    assert active_url("/history/jd/4") == "/job-match"
    assert active_url("/interview/7") == "/interview-sim"           # job-specific questions live under practice
    assert active_url("/interview-sim/2") == "/interview-sim"

    urls = [t["url"] for s in STAGES for t in s["tools"]]
    assert len(urls) == len(set(urls))
    assert all(t["what"] and t["need"] for s in STAGES for t in s["tools"])


def test_tools_guide_and_new_user_journey(client, test_db):
    login(client, _new_user(test_db, "guide-new@test.com"))

    guide = client.get("/tools").get_data(as_text=True)
    assert "What can you do here?" in guide
    assert "Update with AI" in guide and "You need:" in guide
    assert "Needs a job match first" in guide                         # honest about prerequisites
    assert "0 of 8 steps done" in guide

    dashboard = client.get("/dashboard").get_data(as_text=True)
    assert "Your job-search journey" in dashboard and "Save my resume" in dashboard


def test_journey_marks_done_and_next():
    from routes.guide import journey_steps

    facts = {"versions": 1, "resumes": 1, "quality": 0, "matches": 2, "accepted": 0, "saved_jobs": 0,
             "roadmap": 0, "interviews": 0, "applications": 0}
    j = journey_steps(facts)

    assert j["done"] == 2
    assert [s["title"] for s in j["steps"] if s["next"]] == ["Check its quality"]


def test_pick_page_explains_the_tool(client, test_db):
    login(client, _new_user(test_db, "new-ux@test.com"))
    page = client.get("/pick/projects").get_data(as_text=True)

    assert "How Project Ideas works" in page and "Match a job" in page


# ---------------- Update Resume with AI: engine ----------------

def test_validate_changes_never_invents():
    from resume_parser.resume_updater import validate_changes

    message = "I learned Redis and built a chat app with Flask and Socket.IO that 50 students used."
    raw = [
        {"section": "skills", "action": "add", "text": "Redis, Kubernetes, Docker"},
        {"section": "projects", "action": "add",
         "text": "Chat App | Flask, Socket.IO\n- Real-time chat used by 50 students\n- Cut latency by 40%"},
        {"section": "projects", "action": "add", "text": "Shop | Django\n- Online shop"},
        {"section": "projects", "action": "replace", "replaces": "This line is not in the resume", "text": "x"},
        {"section": "hobbies", "action": "add", "text": "Chess"},
    ]

    changes, notes = validate_changes(raw, PYTHON_FRESHER, message)
    by = {c["text"].split("\n")[0]: c for c in changes}

    assert by["Redis"]["section"] == "skills"                    # Docker is already on the resume, Kubernetes never mentioned
    assert any("Kubernetes" in n for n in notes)
    chat = by["Chat App | Flask, Socket.IO"]
    assert "50 students" in chat["text"] and "40%" not in chat["text"] and "[add real number]" in chat["text"]
    assert "\n- " in chat["text"]                                # line breaks are kept
    assert any("Django" in w.lower() or "django" in w for w in by["Shop | Django"]["warnings"])
    assert len(changes) == 3                                     # bad replace and unknown section dropped


def test_apply_updates_puts_lines_in_the_right_sections():
    from resume_parser.resume_updater import apply_updates

    changes = [
        {"section": "skills", "action": "add", "text": "Redis", "replaces": ""},
        {"section": "projects", "action": "add", "text": "Chat App | Flask\n- Real-time chat", "replaces": ""},
        {"section": "certifications", "action": "add", "text": "AWS Cloud Practitioner (2026)", "replaces": ""},
        {"section": "projects", "action": "replace", "text": "Built a fast search frontend for 5,000 books",
         "replaces": "Developed a responsive frontend for searching 5,000 books"},
    ]
    text, applied, skipped = apply_updates(PYTHON_FRESHER, changes)

    assert applied == 4 and not skipped
    assert "Tools: Git, Docker, Redis" in text
    projects = text.index("PROJECTS")
    assert projects < text.index("Chat App | Flask") < text.index("CERTIFICATIONS")
    assert "Built a fast search frontend" in text and "Developed a responsive" not in text


def test_propose_without_ai_finds_new_skills(no_ai):
    from resume_parser.resume_updater import propose_updates

    result = propose_updates(PYTHON_FRESHER, "I learned Redis and Kubernetes this month.")

    assert not result["ai"] and result["notes"]
    assert set(result["changes"][0]["text"].split(", ")) == {"Redis", "Kubernetes"}


# ---------------- Update Resume with AI: pages ----------------

def _fake_updater(monkeypatch, answer):
    from resume_parser import resume_updater
    monkeypatch.setattr(resume_updater, "ask_ai_for_json", lambda *a, **k: answer)


def test_update_flow_creates_new_version(client, test_db, monkeypatch):
    login(client, 1)
    version_id = add_version(client, test_db, "Update base")

    # roadmap task (for a real job match) that the update should tick off
    from test_phase_routes import db, run_job_match
    jd_id = run_job_match(client, test_db)
    connection = db(test_db)
    try:
        cursor = connection.cursor()
        cursor.execute("INSERT INTO roadmap_items (user_id, jd_result_id, skill, priority, status) "
                       "VALUES (1, %s, 'Redis', 'high', 'todo')", (jd_id,))
        connection.commit()
    finally:
        connection.close()

    _fake_updater(monkeypatch, {"changes": [
        {"section": "skills", "action": "add", "text": "Redis", "reason": "You learned it."},
        {"section": "projects", "action": "add", "text": "Chat App | Flask, Socket.IO\n- Real-time chat for classmates"},
    ], "questions": ["How many people used the chat app?"]})

    review = client.post("/resumes/update", data={"resume_source": f"v:{version_id}",
                                                  "message": "I learned Redis and built a chat app with Flask and Socket.IO."})
    page = review.get_data(as_text=True)
    assert "Review the suggested changes" in page and "How many people used the chat app?" in page
    assert 'name="text_1"' in page

    saved = client.post("/resumes/update/save", data={
        "resume_source": f"v:{version_id}", "label": "With chat app", "template": "classic", "tick_roadmap": "1",
        "include_0": "1", "section_0": "skills", "action_0": "add", "text_0": "Redis",
        "include_1": "1", "section_1": "projects", "action_1": "add",
        "text_1": "Chat App | Flask, Socket.IO\n- Real-time chat used by my class",   # edited by the user
    })
    assert saved.status_code == 302 and "/resumes/update/done/" in saved.headers["Location"]

    new = one(test_db, "SELECT * FROM resume_versions WHERE label = 'With chat app'")
    assert new and "Redis" in new["resume_text"] and "Chat App" in new["resume_text"]
    assert "used by my class" in new["resume_text"]
    old = one(test_db, "SELECT resume_text FROM resume_versions WHERE version_id = %s", (version_id,))
    assert "Chat App" not in old["resume_text"]                    # the original is never changed
    assert one(test_db, "SELECT status FROM roadmap_items WHERE skill = 'Redis' AND user_id = 1")["status"] == "done"

    done = client.get(saved.headers["Location"]).get_data(as_text=True)
    assert "With chat app" in done and f"/resumes/compare?a={version_id}" in done

    assert client.get(f"/resumes/{new['version_id']}/file").status_code == 200

    # Another user cannot see the result, download it, or use the resume
    login(client, 2)
    assert client.get(saved.headers["Location"]).status_code == 404
    assert client.get(f"/resumes/{new['version_id']}/file").status_code == 404
    other = client.post("/resumes/update", data={"resume_source": f"v:{version_id}", "message": "I learned Redis."})
    assert other.status_code == 302


def test_update_needs_a_message_and_a_selection(client, test_db, monkeypatch):
    login(client, 1)
    version_id = add_version(client, test_db, "Update base 2")
    _fake_updater(monkeypatch, None)

    short = client.post("/resumes/update", data={"resume_source": f"v:{version_id}", "message": "hi"})
    assert "Please tell us what is new" in short.get_data(as_text=True)

    nothing = client.post("/resumes/update/save", data={"resume_source": f"v:{version_id}", "text_0": "Redis",
                                                        "section_0": "skills", "action_0": "add"})
    assert nothing.status_code == 302 and "/resumes/update" in nothing.headers["Location"]


def test_update_page_for_new_user_explains_first_step(client, test_db):
    login(client, _new_user(test_db, "update-new@test.com"))
    page = client.get("/resumes/update").get_data(as_text=True)

    assert "First, save your current resume" in page and "How it works" in page


def test_claims_the_user_did_not_make_are_flagged_and_skills_not_forgotten(monkeypatch):
    from resume_parser import resume_updater

    monkeypatch.setattr(resume_updater, "ask_ai_for_json", lambda *a, **k: {"changes": [
        {"section": "projects", "action": "add",
         "text": "Chat App | Flask, Socket.IO\n- Supported 50 classmates concurrently\n- Architected a scalable backend"}]})

    result = resume_updater.propose_updates(PYTHON_FRESHER, "I learned Redis and built a chat app with Flask and Socket.IO used by 50 classmates.")

    skills = [c for c in result["changes"] if c["section"] == "skills"]
    assert skills and skills[0]["text"] == "Redis"                 # the AI forgot it; the code adds it
    project = next(c for c in result["changes"] if c["section"] == "projects")
    assert any("concurrently" in w and "scalable" in w for w in project["warnings"])
