"""
Resume Builder: create a resume from scratch, AI wording help that cannot invent
facts, live preview, PDF / Word export, and saving as a normal resume version.
The AI is always faked here.
"""

import io
import json

from werkzeug.datastructures import MultiDict

from conftest import PYTHON_FRESHER, login
from test_phase_routes import add_version, one

FORM = {
    "name": "Riya Patil", "headline": "B.Tech Computer Science student", "email": "riya@example.com",
    "phone": "+91 98765 43210", "location": "Pune", "github": "github.com/riya", "linkedin": "", "portfolio": "",
    "summary": "",
    "skills-0-label": "Languages", "skills-0-items": "Python, Java, SQL",
    "skills-1-label": "", "skills-1-items": "Flask, MySQL, Git",
    "projects-0-title": "Chat App", "projects-0-tech": "Flask, Socket.IO, MySQL", "projects-0-link": "github.com/riya/chat",
    "projects-0-start": "Jan 2026", "projects-0-end": "Mar 2026",
    "projects-0-bullets": "made a real time chat app for my class\n- added login and message history in mysql",
    "experience-0-title": "Backend Intern", "experience-0-org": "Acme Pvt Ltd", "experience-0-location": "Pune",
    "experience-0-start": "Jun 2025", "experience-0-end": "Aug 2025", "experience-0-bullets": "Wrote REST APIs in Flask",
    "education-0-degree": "B.Tech Computer Science", "education-0-school": "SGGSIE&T", "education-0-location": "Nanded",
    "education-0-start": "2023", "education-0-end": "2027", "education-0-score": "CGPA 8.1", "education-0-details": "",
    "certifications-0-name": "AWS Certified Cloud Practitioner", "certifications-0-issuer": "Amazon",
    "certifications-0-date": "Nov 2026", "certifications-0-link": "",
    "achievements": "2nd place, college hackathon 2025",
}


def _new_user(test_db, email):
    from test_phase_routes import db
    connection = db(test_db)
    try:
        cursor = connection.cursor()
        cursor.execute("INSERT INTO users (full_name, email, password) VALUES ('Builder', %s, 'x')", (email,))
        connection.commit()
        return cursor.lastrowid
    finally:
        connection.close()


def _new_draft(client, test_db, title="Test draft", **form):
    client.post("/builder/new", data={"source": "blank", "title": title, **form})
    return one(test_db, "SELECT draft_id FROM resume_drafts WHERE title = %s ORDER BY draft_id DESC LIMIT 1", (title,))["draft_id"]


# ---------------- Form data -> document -> text ----------------

def test_form_becomes_a_resume_every_engine_can_read():
    from resume_parser.resume_form import form_to_doc, form_to_text, parse_form
    from resume_parser.sections import split_sections
    from resume_parser.skill_extractor import extract_skills

    data = parse_form(MultiDict({**FORM, "experience-1-title": "", "experience-1-bullets": ""}))

    assert len(data["experience"]) == 1                     # blank rows are dropped
    assert data["projects"][0]["bullets"].splitlines()[1] == "- added login and message history in mysql"

    doc = form_to_doc(data, "fresher")
    assert [s["key"] for s in doc["sections"]][:3] == ["education", "skills", "projects"]   # fresher order
    assert doc["sections"][2]["items"][0] == {"text": "Chat App | Flask, Socket.IO, MySQL | Jan 2026 - Mar 2026",
                                              "bullet": False, "strong": True}
    assert doc["sections"][2]["items"][2] == {"text": "made a real time chat app for my class", "bullet": True}

    text = form_to_text(data)
    found = {k for k, v in split_sections(text).items() if v.strip()}
    assert {"skills", "projects", "experience", "education", "certifications", "achievements"} <= found
    assert {"Python", "Flask", "MySQL", "Git"} <= set(extract_skills(text))
    assert "Present" not in text                            # an end date the user did not give is never added


def test_unsafe_or_oversized_input_is_cleaned():
    from resume_parser.resume_form import MAX_ENTRIES, clean_data, parse_form

    form = MultiDict({"name": "  Riya   Patil ", "linkedin": "javascript:alert(1)", "github": "github.com/a b",
                      "portfolio": "https://riya.dev", **{f"projects-{i}-title": f"P{i}" for i in range(20)}})
    data = parse_form(form)

    assert data["name"] == "Riya Patil"
    assert data["linkedin"] == "" and data["github"] == "" and data["portfolio"] == "https://riya.dev"
    assert len(data["projects"]) == MAX_ENTRIES

    assert clean_data({"skills": "not a list", "projects": [{"title": "<b>x</b>" * 100}], "evil": 1})["projects"][0]["title"].startswith("<b>")
    assert "evil" not in clean_data({"evil": 1})            # unknown keys are dropped (titles are escaped when shown)


def test_existing_resume_is_read_into_the_form():
    from resume_parser.resume_form import text_to_form

    data = text_to_form(PYTHON_FRESHER)

    assert data["name"] == "Riya Sharma"
    assert data["email"] == "riya@example.com" and data["phone"] == "+91 98765 43210"
    assert data["linkedin"] == "linkedin.com/in/riya" and data["github"] == "github.com/riya"
    assert {"label": "Languages", "items": "Python, SQL, JavaScript"} in data["skills"]
    assert [p["title"] for p in data["projects"]] == ["Expense Tracker API | Python, Flask, MySQL", "Library Portal | JavaScript, HTML, CSS"]
    assert data["projects"][0]["bullets"].splitlines() == ["Built a REST API with Flask and MySQL used by 200+ students",
                                                           "Wrote unit tests with Pytest and deployed the app with Docker"]
    assert data["education"][0]["degree"].startswith("B.Tech in Computer Science")


def test_checklist_and_finish_rules():
    from resume_parser.resume_form import checklist, empty_draft, parse_form

    empty = checklist(empty_draft())
    assert empty["done"] == 0 and not empty["can_finish"]

    full = checklist(parse_form(MultiDict(FORM)))
    assert full["can_finish"] and full["done"] == full["total"] - 1          # only the summary is missing

    risky = checklist(parse_form(MultiDict({**FORM, "email": "riya@", "projects-0-bullets": "I built [what]"})))
    assert any("square brackets" in w for w in risky["warnings"])
    assert any("email" in w for w in risky["warnings"])
    assert any("\"I\"" in w for w in risky["warnings"])


# ---------------- AI help never invents ----------------

def test_ai_bullets_cannot_add_numbers_claims_or_tools(monkeypatch):
    from resume_parser import resume_form
    from resume_parser.resume_form import assist, parse_form

    monkeypatch.setattr(resume_form, "ask_ai_for_json", lambda *a, **k: {"bullets": [
        "Built a real-time chat app with Flask and Socket.IO for classmates",
        "Deployed it on AWS, serving 10,000 users with scalable architecture",
    ]})

    result = assist("bullets", parse_form(MultiDict(FORM)), "projects", 0)

    assert result["ai"] and not result["error"]
    assert "10,000" not in result["text"] and "[add real number]" in result["text"]
    joined = " ".join(result["warnings"])
    assert "deployed" in joined and "scalable" in joined
    assert "AWS" in joined                                  # a tool the user never mentioned is flagged


def test_ai_summary_uses_only_the_resume(monkeypatch):
    from resume_parser import resume_form
    from resume_parser.resume_form import assist, parse_form

    calls = []

    def fake(system, prompt, cache=True):
        calls.append((prompt, cache))
        return {"summary": "Results-driven developer with 5 years of experience in Python and Kubernetes."}

    monkeypatch.setattr(resume_form, "ask_ai_for_json", fake)

    result = assist("summary", parse_form(MultiDict(FORM)))

    prompt, cache = calls[0]
    assert "<resume>" in prompt and "Chat App" in prompt and cache is False
    assert "5 years" not in result["text"]
    assert any("Kubernetes" in w for w in result["warnings"])


def test_ai_help_without_ai_uses_the_users_own_words(no_ai):
    from resume_parser.resume_form import assist, parse_form

    data = parse_form(MultiDict(FORM))

    bullets = assist("bullets", data, "projects", 0)
    assert bullets["text"].splitlines() == ["Made a real time chat app for my class", "Added login and message history in mysql"]
    assert not bullets["ai"] and "not available" in bullets["warnings"][0]

    summary = assist("summary", data)
    assert summary["text"] == ("B.Tech Computer Science student. Skills: Python, Java, SQL, Flask, MySQL, Git. "
                               "Projects include Chat App.")

    assert assist("bullets", {**data, "projects": [{**data["projects"][0], "bullets": "hi"}]}, "projects", 0)["error"]
    assert assist("bullets", data, "projects", 5)["error"]
    assert assist("summary", parse_form(MultiDict({"name": "A"})))["error"]


# ---------------- Word export ----------------

def test_word_file_is_valid_and_ats_readable():
    import zipfile

    from docx_export import doc_to_docx
    from resume_parser.ats_lab import analyze_file
    from resume_parser.document_reader import extract_text_from_bytes
    from resume_parser.resume_form import form_to_doc, parse_form
    from resume_parser.sections import split_sections

    doc = form_to_doc(parse_form(MultiDict({**FORM, "name": "Riya <Patil> & Co \x07"})), "classic")
    data = doc_to_docx(doc)

    archive = zipfile.ZipFile(io.BytesIO(data))
    assert {"[Content_Types].xml", "word/document.xml", "word/styles.xml"} <= set(archive.namelist())
    assert "<w:tbl" not in archive.read("word/document.xml").decode()       # no tables

    text = extract_text_from_bytes("resume.docx", data)
    assert text.splitlines()[0] == "Riya <Patil> & Co "
    assert "- Wrote REST APIs in Flask" in text
    assert {"skills", "projects", "experience", "education", "certifications"} <= {k for k, v in split_sections(text).items() if v.strip()}

    report = analyze_file("resume.docx", data)
    assert not [i for i in report["confirmed"] if i["area"] != "Text extraction"]


def test_pdf_ligatures_are_expanded():
    from resume_parser.document_reader import expand_ligatures
    from resume_parser.sections import heading_section

    assert expand_ligatures("Certiﬁcations") == "Certifications"
    assert heading_section(expand_ligatures("Certiﬁcations")) == "certifications"


# ---------------- Routes ----------------

def test_builder_full_flow(client, test_db, monkeypatch):
    user = _new_user(test_db, "builder-flow@test.com")
    login(client, user, "Riya Patil")

    page = client.get("/builder")
    assert page.status_code == 200 and b"No drafts yet" in page.data and b"no saved resumes yet" in page.data

    draft_id = _new_draft(client, test_db, "Backend resume")
    edit = client.get(f"/builder/{draft_id}")
    assert edit.status_code == 200
    assert b'value="Riya Patil"' in edit.data                  # name taken from the account
    assert b"Live preview" in edit.data and b"Help me write this" in edit.data

    # Autosave returns the live preview and the checklist
    saved = client.post(f"/builder/{draft_id}/autosave", data={**FORM, "template": "technical", "title": "Backend resume"})
    body = saved.get_json()
    assert saved.status_code == 200 and body["saved"]
    assert "Chat App | Flask, Socket.IO, MySQL" in body["html"] and "Technical Skills" in body["html"]
    assert "5 of 6 parts done" in body["checklist"] and "Two or three lines" in body["checklist"]   # only the summary is left
    stored = one(test_db, "SELECT data, template FROM resume_drafts WHERE draft_id = %s", (draft_id,))
    assert json.loads(stored["data"])["projects"][0]["title"] == "Chat App" and stored["template"] == "technical"

    # Add and remove rows without JavaScript
    added = client.post(f"/builder/{draft_id}", data={**FORM, "action": "add:projects"})
    assert added.status_code == 200 and b'name="projects-1-title"' in added.data
    client.post(f"/builder/{draft_id}", data={**FORM, "action": "remove:experience:0"})
    assert json.loads(one(test_db, "SELECT data FROM resume_drafts WHERE draft_id = %s", (draft_id,))["data"])["experience"] == []
    client.post(f"/builder/{draft_id}/autosave", data={**FORM, "template": "technical"})

    # AI help (faked) through the route
    from resume_parser import resume_form
    monkeypatch.setattr(resume_form, "ask_ai_for_json", lambda *a, **k: {"bullets": ["Built a chat app used by 300 students"]})
    help_ = client.post(f"/builder/{draft_id}/assist", data={**FORM, "kind": "bullets", "section": "projects", "index": "0"}).get_json()
    assert "[add real number]" in help_["text"] and "300" not in help_["text"]

    # Downloads
    pdf = client.get(f"/builder/{draft_id}/export.pdf")
    assert pdf.status_code == 200 and pdf.data.startswith(b"%PDF") and "Riya_Patil_Resume.pdf" in pdf.headers["Content-Disposition"]
    docx = client.get(f"/builder/{draft_id}/export.docx")
    assert docx.status_code == 200 and docx.data.startswith(b"PK")
    assert client.get(f"/builder/{draft_id}/export.exe").status_code == 404

    # Finish: a normal resume version, usable by every tool
    done = client.post(f"/builder/{draft_id}/finish", data={"label": "Built v1"}, follow_redirects=True)
    assert done.status_code == 200 and b"Built v1" in done.data and b"Quick check of your new file" in done.data
    version = one(test_db, "SELECT * FROM resume_versions WHERE user_id = %s AND label = 'Built v1'", (user,))
    assert "Chat App | Flask, Socket.IO, MySQL" in version["resume_text"] and "PROJECTS" not in version["resume_text"]
    assert open(version["file_path"], "rb").read(4) == b"%PDF"
    assert one(test_db, "SELECT version_id FROM resume_drafts WHERE draft_id = %s", (draft_id,))["version_id"] == version["version_id"]

    # The new version works in other tools
    assert client.get(f"/job-match?version={version['version_id']}").status_code == 200
    word = client.get(f"/resumes/{version['version_id']}/file.docx")
    assert word.status_code == 200 and word.data.startswith(b"PK")
    from resume_parser.document_reader import extract_text_from_bytes
    assert "Chat App | Flask, Socket.IO, MySQL" in extract_text_from_bytes("r.docx", word.data)

    listing = client.get("/builder")
    assert b"Backend resume" in listing.data and b"Built v1" in listing.data


def test_builder_finish_needs_the_basics(client, test_db):
    user = _new_user(test_db, "builder-basics@test.com")
    login(client, user)

    draft_id = _new_draft(client, test_db, "Empty draft")
    client.post(f"/builder/{draft_id}/autosave", data={"name": "", "skills-0-items": "Python"})

    response = client.post(f"/builder/{draft_id}/finish", data={"label": "x"}, follow_redirects=True)

    assert b"Add your name" in response.data
    assert one(test_db, "SELECT COUNT(*) AS n FROM resume_versions WHERE user_id = %s", (user,))["n"] == 0


def test_start_from_a_saved_version(client, test_db):
    user = _new_user(test_db, "builder-import@test.com")
    login(client, user)

    version_id = add_version(client, test_db, "Uploaded v1")
    client.post("/builder/new", data={"source": f"v:{version_id}"})
    draft = one(test_db, "SELECT * FROM resume_drafts WHERE user_id = %s ORDER BY draft_id DESC LIMIT 1", (user,))
    data = json.loads(draft["data"])

    assert draft["title"] == "Uploaded v1 (edited)"
    assert data["name"] == "Riya Sharma" and data["projects"] and data["skills"]
    assert one(test_db, "SELECT COUNT(*) AS n FROM resume_versions WHERE user_id = %s", (user,))["n"] == 1   # nothing new saved

    # Word download of an uploaded version is rebuilt from its text
    word = client.get(f"/resumes/{version_id}/file.docx")
    assert word.status_code == 200 and word.data.startswith(b"PK")


def test_other_users_cannot_touch_a_draft(client, test_db):
    owner = _new_user(test_db, "builder-owner@test.com")
    other = _new_user(test_db, "builder-other@test.com")

    login(client, owner)
    draft_id = _new_draft(client, test_db, "Private draft")
    client.post(f"/builder/{draft_id}/autosave", data=FORM)
    client.post(f"/builder/{draft_id}/finish", data={"label": "Owner version"})
    version_id = one(test_db, "SELECT version_id FROM resume_versions WHERE label = 'Owner version'")["version_id"]

    login(client, other)
    assert client.get(f"/builder/{draft_id}").status_code == 404
    assert client.post(f"/builder/{draft_id}/autosave", data={"name": "Hacker"}).status_code == 404
    assert client.post(f"/builder/{draft_id}/assist", data={"kind": "summary"}).status_code == 404
    assert client.get(f"/builder/{draft_id}/export.pdf").status_code == 404
    assert client.post(f"/builder/{draft_id}/finish").status_code == 404
    assert client.get(f"/builder/{draft_id}/done/{version_id}").status_code == 404
    assert client.post(f"/builder/{draft_id}/delete").status_code == 404
    assert client.get(f"/resumes/{version_id}/file.docx").status_code == 404
    assert client.post("/builder/new", data={"source": f"v:{version_id}"}).status_code == 404
    assert b"Private draft" not in client.get("/builder").data

    stored = one(test_db, "SELECT data FROM resume_drafts WHERE draft_id = %s", (draft_id,))
    assert json.loads(stored["data"])["name"] == "Riya Patil"

    login(client, owner)
    client.post(f"/builder/{draft_id}/delete")
    assert one(test_db, "SELECT COUNT(*) AS n FROM resume_drafts WHERE draft_id = %s", (draft_id,))["n"] == 0
    assert one(test_db, "SELECT COUNT(*) AS n FROM resume_versions WHERE version_id = %s", (version_id,))["n"] == 1


def test_builder_is_in_the_sidebar_and_guide(client, test_db):
    user = _new_user(test_db, "builder-nav@test.com")
    login(client, user)

    dashboard = client.get("/dashboard")
    assert b'href="/builder"' in dashboard.data and b"I don't have one: build it" in dashboard.data

    from navigation import active_url
    assert active_url("/builder/12") == "/builder"
    assert b"Resume Builder" in client.get("/tools").data


# ---------------- Voice mode ----------------

def test_spoken_answers_are_written_the_resume_way():
    from resume_parser.resume_form import normalize_spoken, spoken_skills

    assert normalize_spoken("built a chat app with flask and socket io next point stored data in my sql full stop") == \
        "built a chat app with flask and Socket.IO\nstored data in MySQL."
    assert normalize_spoken("I used c plus plus comma java script and node js") == "I used C++, JavaScript and Node.js"
    assert normalize_spoken("each node of the tree") == "each node of the tree"           # "node" alone only in skill lists

    assert spoken_skills("python java and my sql and flask") == {"skills": ["Python", "Java", "Flask", "MySQL"], "other": []}
    assert set(spoken_skills("I know react js, node and git hub")["skills"]) == {"React", "Node.js", "GitHub"}
    assert spoken_skills("C plus plus and pandas")["skills"] == ["C++", "Pandas"]
    # Words we do not recognise are returned for the user to confirm, never added silently
    assert spoken_skills("um I am good at python and blender and tally prime") == {"skills": ["Python"], "other": ["blender", "tally prime"]}
    assert spoken_skills("flask socket io")["other"] == ["Socket.IO"]


def test_voice_route_and_page(client, test_db):
    owner = _new_user(test_db, "voice-owner@test.com")
    other = _new_user(test_db, "voice-other@test.com")
    login(client, owner)

    start = client.post("/builder/new", data={"source": "blank", "title": "Spoken draft", "voice": "1"})
    assert start.status_code == 302 and start.headers["Location"].endswith("?voice=1")
    draft_id = one(test_db, "SELECT draft_id FROM resume_drafts WHERE title = 'Spoken draft'")["draft_id"]

    page = client.get(f"/builder/{draft_id}?voice=1").get_data(as_text=True)
    assert 'id="voice-panel"' in page and "data-voice-invite" in page and "builder_voice.js" in page
    assert 'name="certifications-0-name"' in page                # every section has a row voice can fill
    assert "Start by speaking" in client.get("/builder").get_data(as_text=True)

    skills = client.post(f"/builder/{draft_id}/voice", data={"kind": "skills", "text": "python and my sql"}).get_json()
    assert skills == {"skills": ["Python", "MySQL"], "other": []}
    text = client.post(f"/builder/{draft_id}/voice", data={"text": "used git hub next point wrote tests"}).get_json()
    assert text == {"text": "used GitHub\nwrote tests"}

    login(client, other)
    assert client.post(f"/builder/{draft_id}/voice", data={"text": "x"}).status_code == 404
