"""
Job Discovery (real postings from job APIs, ranked by match) and Skill Demand pages.
"""

from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, session

from agents import memory
from models import repository
from models.repository import _execute
from resume_parser import job_sources
from resume_parser.job_discovery import previous_snapshot, recommend, save_snapshot, skill_demand
from resume_parser.job_requirements import extract_requirements
from security import login_required, rate_limit

discover = Blueprint("discover", __name__)


def _ready():
    try:
        return repository.has_table("job_postings")
    except Exception:
        return False


def _not_ready():
    flash("Run the database upgrade (database/upgrade_v8.sql) to use Job Discovery.", "warning")
    return redirect("/dashboard")


@discover.route("/discover", methods=["GET", "POST"])
@login_required
@rate_limit("discover", 10, 600)
def jobs():

    if not _ready():
        return _not_ready()

    user_id = session["user_id"]
    query, source, found, ranked = "", "", None, None

    if request.method == "POST":
        query = request.form.get("query", "").strip()[:100]
        source = request.form.get("resume_source", "")

        if len(query) < 2:
            flash("Please enter a job title or skill to search for.", "danger")
            return redirect("/discover")

        found = job_sources.search(query, refresh=request.form.get("refresh") == "1")
        resume_text = repository.resume_text_from_source(user_id, source)

        if resume_text:
            ranked = recommend(resume_text, found["jobs"])
        elif source and source != "none":
            flash("The text of that resume is not available any more. Please choose another one.", "warning")

    return render_template("discover.html", query=query, source=source, found=found, ranked=ranked,
                           sources=repository.resume_sources(user_id), adzuna=job_sources.adzuna_configured())


def _posting_or_404(posting_id):
    posting = job_sources.get_posting(posting_id)
    if not posting:
        abort(404)
    return posting


@discover.route("/discover/<int:posting_id>/save", methods=["POST"])
@login_required
@rate_limit("save_job", 20, 600, "/discover")
def save(posting_id):
    """Save a posting to the user's saved jobs, optionally also to the applications tracker."""

    p = _posting_or_404(posting_id)
    user_id = session["user_id"]

    description = (p["description"] or "") + (f"\n\nSource: {p['url']}" if p.get("url") else "")
    requirements = extract_requirements(p["description"] or "", p["title"], p["company"] or "", use_ai=False)
    job_id = repository.save_job(user_id, p["title"][:200], (p["company"] or "")[:200], description, requirements)

    if request.form.get("track") == "1" and repository.has_table("applications"):
        _execute("INSERT INTO applications (user_id, company, job_title, status, job_url, saved_job_id) "
                 "VALUES (%s, %s, %s, 'saved', %s, %s)",
                 (user_id, (p["company"] or "Not provided")[:200], p["title"][:200], (p["url"] or "")[:500], job_id))
        flash("Saved to your jobs and added to the applications tracker.", "success")
    else:
        flash("Saved to your jobs.", "success")

    return redirect(f"/jobs/{job_id}")


@discover.route("/skill-demand", methods=["GET", "POST"])
@login_required
@rate_limit("skill_demand", 10, 600)
def demand():

    if not _ready():
        return _not_ready()

    user_id = session["user_id"]
    query, source, result, found, previous_day = "", "", None, None, None

    if request.method == "POST":
        query = job_sources.normalize_query(request.form.get("query", ""))
        source = request.form.get("resume_source", "")

        if len(query) < 2:
            flash("Please enter a job role, for example \"python developer\".", "danger")
            return redirect("/skill-demand")

        found = job_sources.search(query)
        previous, previous_day = previous_snapshot(query)
        result = skill_demand(found["jobs"], repository.resume_text_from_source(user_id, source),
                              previous if previous_day else None)

        if result["total"]:
            save_snapshot(query, {s["skill"]: s["count"] for s in result["skills"]}, result["total"], found["sources"])

            todo = [s["skill"] for s in result["skills"] if s["priority"] == "high"][:5]
            if todo:
                memory.remember(user_id, "learning_progress",
                                f"Skills in demand for {query} not yet on resume: {', '.join(todo)} ({date.today():%d %b %Y})",
                                source="skill_demand")

    return render_template("skill_demand.html", query=query, source=source, result=result, found=found,
                           previous_day=previous_day, sources=repository.resume_sources(user_id))
