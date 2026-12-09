"""
AI Interview Simulator (one question at a time, follow-ups, final report)
and company-specific interview preparation.
"""

import json

from flask import Blueprint, abort, flash, redirect, render_template, request, session

from agents import memory
from models import repository
from models.repository import _execute, _query
from resume_parser.interview_sim import (KINDS, QUESTIONS_PER_SESSION, company_prep, evaluate, final_report,
                                         next_question, question_score)
from resume_parser.job_requirements import extract_requirements
from security import login_required, rate_limit

interview_sim = Blueprint("interview_sim", __name__)


def _ready():
    try:
        return repository.has_table("interview_sessions")
    except Exception:
        return False


def _session_row(session_id):
    row = _query("SELECT * FROM interview_sessions WHERE session_id = %s AND user_id = %s",
                 (session_id, session["user_id"]), one=True)
    if not row:
        abort(404)
    return row


def _turns(session_id):
    rows = _query("SELECT * FROM interview_turns WHERE session_id = %s ORDER BY turn_no", (session_id,))
    for r in rows:
        r["feedback"] = repository.loads(r.get("feedback"), None)
        r["score"] = question_score(r["feedback"])
    return rows


def _resume_for(row):
    if not row.get("jd_result_id"):
        return ""
    jd = repository.get_jd_result(session["user_id"], row["jd_result_id"])
    return repository.resume_text_for(jd) if jd else ""


def _add_question(row, history):
    q = next_question(row["kind"], row.get("company"), row.get("role"), _resume_for(row), history)
    _execute("INSERT INTO interview_turns (session_id, turn_no, category, question, is_follow_up) VALUES (%s, %s, %s, %s, %s)",
             (row["session_id"], len(history) + 1, q["category"][:30], q["question"], q["is_follow_up"]))


def _finish(row, turns):
    report = final_report([t for t in turns if t.get("feedback")])
    _execute("UPDATE interview_sessions SET status = 'done', report = %s, finished_at = CURRENT_TIMESTAMP "
             "WHERE session_id = %s AND user_id = %s", (json.dumps(report), row["session_id"], session["user_id"]))

    if report["overall"] is not None:
        weak = ", ".join(c for c, v in report["criteria"].items() if v < 60) or "none"
        memory.remember(session["user_id"], "interview_performance",
                        f"{KINDS[row['kind']]} interview: {report['overall']}/100, weak areas: {weak}", source="interview")


@interview_sim.route("/interview-sim")
@login_required
def home():

    if not _ready():
        flash("Run the database upgrade (database/upgrade_v8.sql) to use the Interview Simulator.", "warning")
        return redirect("/dashboard")

    sessions = _query("SELECT session_id, kind, company, role, status, report, created_at FROM interview_sessions "
                      "WHERE user_id = %s ORDER BY session_id DESC LIMIT 20", (session["user_id"],))
    for s in sessions:
        s["report"] = repository.loads(s.get("report"), None)

    return render_template("interview_sim.html", kinds=KINDS, sessions=sessions,
                           analyses=repository.list_jd_results(session["user_id"], limit=10),
                           per_session=QUESTIONS_PER_SESSION)


@interview_sim.route("/interview-sim/start", methods=["POST"])
@login_required
@rate_limit("interview_sim_start", 6, 600, "/interview-sim")
def start():

    kind = request.form.get("kind", "technical")
    if kind not in KINDS or not _ready():
        abort(400)

    jd_id = request.form.get("jd_result_id", "")
    jd = repository.get_jd_result(session["user_id"], int(jd_id)) if jd_id.isdigit() else None
    role = request.form.get("role", "").strip()[:200] or (jd["job_title"] if jd else "")

    new_id, _ = _execute(
        "INSERT INTO interview_sessions (user_id, kind, company, role, jd_result_id) VALUES (%s, %s, %s, %s, %s)",
        (session["user_id"], kind, request.form.get("company", "").strip()[:200], role, jd["jd_result_id"] if jd else None))

    _add_question(_session_row(new_id), [])

    return redirect(f"/interview-sim/{new_id}")


@interview_sim.route("/interview-sim/<int:session_id>")
@login_required
def view(session_id):

    row = _session_row(session_id)
    turns = _turns(session_id)
    current = next((t for t in turns if not t.get("answer")), None)

    return render_template("interview_session.html", row=row, turns=turns, current=current, kinds=KINDS,
                           report=repository.loads(row.get("report"), None), per_session=QUESTIONS_PER_SESSION)


@interview_sim.route("/interview-sim/<int:session_id>/answer", methods=["POST"])
@login_required
@rate_limit("interview_sim_answer", 30, 600)
def answer(session_id):

    row = _session_row(session_id)
    if row["status"] != "active":
        return redirect(f"/interview-sim/{session_id}")

    text = request.form.get("answer", "").strip()
    if not 10 <= len(text) <= 4000:
        flash("Please write an answer of at least one sentence (max 4000 characters).", "danger")
        return redirect(f"/interview-sim/{session_id}")

    turns = _turns(session_id)
    current = next((t for t in turns if not t.get("answer")), None)
    if not current:
        return redirect(f"/interview-sim/{session_id}")

    feedback = evaluate(current["question"], text, _resume_for(row), row.get("role"))
    _execute("UPDATE interview_turns SET answer = %s, feedback = %s WHERE turn_id = %s",
             (text, json.dumps(feedback), current["turn_id"]))

    turns = _turns(session_id)
    history = [{"question": t["question"], "answer": t["answer"]} for t in turns if t.get("answer")]

    if len(history) >= QUESTIONS_PER_SESSION:
        _finish(row, turns)
    else:
        _add_question(row, history)

    return redirect(f"/interview-sim/{session_id}")


@interview_sim.route("/interview-sim/<int:session_id>/finish", methods=["POST"])
@login_required
def finish(session_id):

    row = _session_row(session_id)
    if row["status"] == "active":
        _finish(row, _turns(session_id))
    return redirect(f"/interview-sim/{session_id}")


@interview_sim.route("/interview-sim/<int:session_id>/delete", methods=["POST"])
@login_required
def delete(session_id):
    _execute("DELETE FROM interview_sessions WHERE session_id = %s AND user_id = %s", (session_id, session["user_id"]))
    flash("Interview deleted.", "success")
    return redirect("/interview-sim")


@interview_sim.route("/company-prep", methods=["GET", "POST"])
@login_required
@rate_limit("company_prep", 6, 600)
def prep():

    result = None

    if request.method == "POST":
        company = request.form.get("company", "").strip()[:200]
        role = request.form.get("role", "").strip()[:200]
        jd = request.form.get("job_description", "").strip()[:20000]

        if not company or not role:
            flash("Please enter the company and the role.", "danger")
            return redirect("/company-prep")

        requirements = extract_requirements(jd, role, company, use_ai=False) if len(jd) >= 100 else None
        result = company_prep(company, role, jd, requirements)

    return render_template("company_prep.html", result=result)
