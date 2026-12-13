"""
"All tools" guide page and the job-search journey checklist (also shown on the dashboard).
Everything is worked out from the user's own saved data.
"""

from flask import Blueprint, render_template, session

from models import repository
from models.repository import _query
from navigation import STAGES
from security import login_required

guide = Blueprint("guide", __name__)


def _count(sql, params, table):
    try:
        if not repository.has_table(table):
            return 0
        row = _query(sql, params, one=True)
        return int((row or {}).get("n") or 0)
    except Exception:
        return 0


def user_facts(user_id):
    """Small counts used to show what the user has done and what a tool needs."""

    one = (user_id,)
    return {
        "versions": _count("SELECT COUNT(*) AS n FROM resume_versions WHERE user_id = %s", one, "resume_versions"),
        "resumes": _count("SELECT COUNT(*) AS n FROM resumes WHERE user_id = %s", one, "resumes"),
        "quality": _count("SELECT COUNT(*) AS n FROM general_results g JOIN resumes r ON r.resume_id = g.resume_id "
                          "WHERE r.user_id = %s", one, "general_results"),
        "matches": _count("SELECT COUNT(*) AS n FROM jd_results jd JOIN resumes r ON r.resume_id = jd.resume_id "
                          "WHERE r.user_id = %s", one, "jd_results"),
        "accepted": _count("SELECT COUNT(*) AS n FROM resume_suggestions WHERE user_id = %s AND status = 'accepted'",
                           one, "resume_suggestions"),
        "saved_jobs": _count("SELECT COUNT(*) AS n FROM saved_jobs WHERE user_id = %s", one, "saved_jobs"),
        "roadmap": _count("SELECT COUNT(*) AS n FROM roadmap_items WHERE user_id = %s", one, "roadmap_items"),
        "interviews": _count("SELECT COUNT(*) AS n FROM interview_sessions WHERE user_id = %s AND status = 'done'",
                             one, "interview_sessions")
        + _count("SELECT COUNT(*) AS n FROM interview_answers WHERE user_id = %s", one, "interview_answers"),
        "applications": _count("SELECT COUNT(*) AS n FROM applications WHERE user_id = %s", one, "applications"),
    }


def journey_steps(facts):
    """
    The job-search journey as a checklist. The first step that is not done is marked "next".
    """

    steps = [
        ("Save your resume", "Upload it once, or build one from scratch; every tool can reuse it.", "/resumes",
         facts["versions"] > 0 or facts["resumes"] > 0),
        ("Check its quality", "Fix sections, contact details and writing.", "/general-analyzer", facts["quality"] > 0),
        ("Match it to a job", "See which requirements you meet and which are missing.", "/job-match", facts["matches"] > 0),
        ("Improve it", "Accept AI rewrites or add what you learned.", "/pick/assistant",
         facts["accepted"] > 0 or facts["versions"] > 1),
        ("Find real jobs", "Search openings ranked by your match.", "/discover", facts["saved_jobs"] > 0),
        ("Close skill gaps", "Turn missing skills into a learning plan.", "/roadmap", facts["roadmap"] > 0),
        ("Practise interviews", "Answer an AI interviewer and get a report.", "/interview-sim", facts["interviews"] > 0),
        ("Apply and track", "Keep every application on one board.", "/applications", facts["applications"] > 0),
    ]

    out, next_set = [], False
    for title, text, url, done in steps:
        is_next = not done and not next_set
        next_set = next_set or is_next
        out.append({"title": title, "text": text, "url": url, "done": done, "next": is_next})

    return {"steps": out, "done": sum(s["done"] for s in out), "total": len(out)}


def _missing_need(tool, facts):
    """A short reason why a tool cannot be used yet, or None."""

    need = tool.get("need", "")
    if need == "A job match" and not facts["matches"]:
        return "Needs a job match first"
    if need.startswith("A saved resume") and not (facts["versions"] or facts["matches"]):
        return "Save a resume first"
    if need.startswith("Some applications") and not facts["applications"]:
        return "Add applications first"
    return None


@guide.route("/tools")
@login_required
def tools():

    facts = user_facts(session["user_id"])

    stages = [{**s, "tools": [{**t, "blocked": _missing_need(t, facts)} for t in s["tools"] if t["url"] != "/tools"]}
              for s in STAGES if s["key"] not in ("home", "account")]

    return render_template("tools.html", stages=stages, journey=journey_steps(facts))
