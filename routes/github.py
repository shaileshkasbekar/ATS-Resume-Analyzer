"""
GitHub portfolio analysis page. Public repositories via the official GitHub API.
GitHub OAuth (private repositories) is not implemented: it needs an OAuth app to be configured.
"""

import json

from flask import Blueprint, flash, redirect, render_template, request, session

from agents import memory
from models import repository
from models.repository import _execute, _query
from resume_parser.github_portfolio import GitHubError, analyze, fetch_profile, valid_username
from security import login_required, rate_limit

github = Blueprint("github", __name__)


def _target_skills(user_id, job_id):
    if not job_id.isdigit():
        return [], ""
    job = repository.get_saved_job(user_id, int(job_id))
    reqs = (job or {}).get("requirements_data") or {}
    names = [m["name"] for m in reqs.get("mandatory_skills", []) + reqs.get("preferred_skills", [])]
    return names, (job or {}).get("title", "")


@github.route("/github", methods=["GET", "POST"])
@login_required
@rate_limit("github", 5, 600)
def portfolio():

    user_id = session["user_id"]

    if not repository.has_table("github_profiles"):
        flash("Run the database upgrade (database/upgrade_v8.sql) to use the GitHub analysis.", "warning")
        return redirect("/dashboard")

    if request.method == "POST":

        username = request.form.get("username", "").strip().lstrip("@")
        if not valid_username(username):
            flash("Please enter a valid GitHub username.", "danger")
            return redirect("/github")

        target, job_title = _target_skills(user_id, request.form.get("job_id", ""))
        resume_text = repository.resume_text_from_source(user_id, request.form.get("resume_source", ""))

        try:
            result = analyze(fetch_profile(username), resume_text, target)
        except GitHubError as error:
            flash(str(error), "danger")
            return redirect("/github")

        result["job_title"] = job_title
        result["compared_resume"] = bool(resume_text)

        _execute("INSERT INTO github_profiles (user_id, username, analysis) VALUES (%s, %s, %s) "
                 "ON DUPLICATE KEY UPDATE username = VALUES(username), analysis = VALUES(analysis), fetched_at = CURRENT_TIMESTAMP",
                 (user_id, result["username"], json.dumps(result)))
        memory.remember(user_id, "github_username", result["username"], source="github")

        return redirect("/github")

    row = _query("SELECT username, analysis, fetched_at FROM github_profiles WHERE user_id = %s", (user_id,), one=True)

    return render_template("github.html", row=row, result=repository.loads((row or {}).get("analysis"), None),
                           sources=repository.resume_sources(user_id), saved_jobs=repository.list_saved_jobs(user_id))


@github.route("/github/delete", methods=["POST"])
@login_required
def delete():
    _execute("DELETE FROM github_profiles WHERE user_id = %s", (session["user_id"],))
    flash("GitHub analysis removed.", "success")
    return redirect("/github")
