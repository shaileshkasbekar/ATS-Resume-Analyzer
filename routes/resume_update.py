"""
Update Resume with AI: the user says what is new, reviews the suggested changes,
and approves them. The result is saved as a NEW resume version (the old one stays).
"""

import os
import uuid
from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, session

from agents import memory
from config import Config
from models import repository
from models.repository import _execute
from pdf_export import html_to_pdf
from resume_parser.document_reader import extract_text
from resume_parser.resume_builder import TEMPLATES, build_resume
from resume_parser.resume_updater import (EXAMPLES, MAX_CHANGES, SECTIONS, added_skills, apply_updates, clean_lines,
                                          propose_updates)
from resume_parser.ai_validation import clean_text
from security import login_required, rate_limit

resume_update = Blueprint("resume_update", __name__)


def _ready():
    return repository.has_table("resume_versions")


@resume_update.route("/resumes/update", methods=["GET", "POST"])
@login_required
@rate_limit("resume_update", 8, 600, "/resumes/update")
def update():

    if not _ready():
        flash("Run the database upgrade (database/upgrade_v5.sql) to use resume versions.", "warning")
        return redirect("/dashboard")

    user_id = session["user_id"]
    sources = repository.resume_sources(user_id)

    if request.method == "POST":

        source = request.form.get("resume_source", "")
        message = request.form.get("message", "").strip()

        resume_text = repository.resume_text_from_source(user_id, source)

        if not resume_text.strip():
            flash("Please choose one of your saved resumes.", "danger")
            return redirect("/resumes/update")

        if len(message) < 10:
            flash("Please tell us what is new in a sentence or two, for example \"I learned Docker\".", "danger")
            return render_template("resume_update.html", sources=sources, source=source, message=message, examples=EXAMPLES)

        proposal = propose_updates(resume_text, message)

        return render_template("resume_update_review.html", proposal=proposal, source=source, message=message[:3000],
                               sections=SECTIONS, templates=TEMPLATES,
                               label=f"Updated {date.today():%d %b %Y}"[:100])

    return render_template("resume_update.html", sources=sources, source=request.args.get("source", ""),
                           message="", examples=EXAMPLES)


def _approved_changes(form):
    """Rebuilds the approved changes from the review form (the user may have edited them)."""

    changes = []

    for i in range(MAX_CHANGES):

        if form.get(f"include_{i}") != "1":
            continue

        section = form.get(f"section_{i}", "")
        action = form.get(f"action_{i}", "add")
        text = clean_lines(form.get(f"text_{i}", ""))

        if section in SECTIONS and action in ("add", "replace") and text:
            changes.append({"section": section, "action": action, "text": text,
                            "replaces": clean_text(form.get(f"replaces_{i}", ""), 600)})

    return changes


@resume_update.route("/resumes/update/save", methods=["POST"])
@login_required
@rate_limit("resume_update_save", 10, 600, "/resumes/update")
def save():

    user_id = session["user_id"]
    source = request.form.get("resume_source", "")
    resume_text = repository.resume_text_from_source(user_id, source)

    if not resume_text.strip() or not _ready():
        flash("That resume is not available any more. Please start again.", "danger")
        return redirect("/resumes/update")

    changes = _approved_changes(request.form)

    if not changes:
        flash("No changes were selected, so nothing was saved.", "warning")
        return redirect(f"/resumes/update?source={source}")

    new_text, applied, skipped = apply_updates(resume_text, changes)

    template = request.form.get("template", "classic")
    template = template if template in TEMPLATES else "classic"

    doc = build_resume(new_text, [], template)
    pdf = html_to_pdf(render_template("resume_doc.html", doc=doc), doc["css"])

    os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
    file_name = f"resume_updated_{date.today():%Y%m%d}.pdf"
    path = os.path.join(Config.UPLOAD_FOLDER, f"{uuid.uuid4().hex[:8]}_{file_name}")
    with open(path, "wb") as file:
        file.write(pdf)

    label = clean_text(request.form.get("label"), 100) or f"Updated {date.today():%d %b %Y}"
    version_id = repository.add_version(user_id, label, file_name, path, extract_text(path) or new_text)

    # Connect to the rest of the platform: tick off roadmap tasks for skills now on the resume
    skills = added_skills(changes, resume_text)
    ticked = 0
    if skills and request.form.get("tick_roadmap") == "1" and repository.has_table("roadmap_items"):
        marks = ", ".join(["%s"] * len(skills))
        _, ticked = _execute(
            f"UPDATE roadmap_items SET status = 'done', completed_at = CURRENT_TIMESTAMP "
            f"WHERE user_id = %s AND status != 'done' AND LOWER(skill) IN ({marks})", (user_id, *[s.lower() for s in skills]))
    if skills:
        memory.remember(user_id, "learning_progress", f"Added to resume on {date.today():%d %b %Y}: {', '.join(skills)}",
                        source="resume_update")

    message = f"Saved \"{label}\" with {applied} change(s). Your earlier version was not changed."
    if ticked:
        message += f" {ticked} roadmap task(s) marked as done."
    if skipped:
        message += f" {len(skipped)} rewrite(s) could not be placed and were left out."
    flash(message, "success")

    previous = source[2:] if source.startswith("v:") else ""
    return redirect(f"/resumes/update/done/{version_id}" + (f"?previous={previous}" if previous.isdigit() else ""))


@resume_update.route("/resumes/update/done/<int:version_id>")
@login_required
def done(version_id):

    version = repository.get_version(session["user_id"], version_id)
    if not version:
        abort(404)

    previous = request.args.get("previous", "")
    previous = previous if previous.isdigit() and repository.get_version(session["user_id"], int(previous)) else ""

    return render_template("resume_update_done.html", version=version, previous=previous,
                           saved_jobs=repository.list_saved_jobs(session["user_id"])[:5])
