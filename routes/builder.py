"""
Resume Builder: create a resume from scratch (or from a saved version) with a guided
form, AI writing help, a live preview and PDF / Word downloads.

A draft keeps the form while the user works (table resume_drafts, upgrade_v9).
"Finish" saves a normal resume version (PDF + text), so every other tool can use it.
Templates, PDF export, scoring and the honesty checks are the existing ones.
"""

import os
import re
import uuid
from datetime import date

from flask import Blueprint, Response, abort, flash, jsonify, redirect, render_template, request, session

from config import Config
from docx_export import DOCX_MIME, doc_to_docx
from models import repository
from pdf_export import html_to_pdf
from resume_parser.ai_validation import clean_text
from resume_parser.ats_lab import analyze_file
from resume_parser.resume_builder import TEMPLATES
from resume_parser.resume_form import (ENTRY_FIELDS, MAX_ENTRIES, MAX_SKILL_ROWS, assist, checklist, clean_data,
                                       empty_draft, form_to_doc, form_to_text, normalize_spoken, parse_form, spoken_skills,
                                       text_to_form)
from security import login_required, rate_limit, rate_limited

builder = Blueprint("builder", __name__)

MAX_DRAFTS = 20


def _ready():
    return repository.has_table("resume_drafts") and repository.has_table("resume_versions")


def _not_ready():
    flash("Run the database upgrade (database/upgrade_v9.sql) to use the Resume Builder.", "warning")
    return redirect("/dashboard")


def _draft(draft_id):
    """The user's own draft (404 otherwise), with clean data."""

    draft = repository.get_draft(session["user_id"], draft_id)

    if not draft:
        abort(404)

    draft["data"] = clean_data(draft["data"])
    draft["template"] = draft["template"] if draft["template"] in TEMPLATES else "modern"

    return draft


def _template(value, default="modern"):
    return value if value in TEMPLATES else default


def _file_name(data, extension):
    name = re.sub(r"[^A-Za-z0-9]+", "_", data.get("name") or "").strip("_") or "Resume"
    return f"{name}_Resume.{extension}"


def _pdf(doc):
    return html_to_pdf(render_template("resume_doc.html", doc=doc), doc["css"])


# =========================================
# Drafts list / start
# =========================================

@builder.route("/builder")
@login_required
def index():

    if not _ready():
        return _not_ready()

    user_id = session["user_id"]

    return render_template("builder.html", drafts=repository.list_drafts(user_id),
                           versions=repository.list_versions(user_id), max_drafts=MAX_DRAFTS)


@builder.route("/builder/new", methods=["POST"])
@login_required
@rate_limit("builder_new", 10, 600, "/builder")
def new():

    if not _ready():
        return _not_ready()

    user_id = session["user_id"]

    if len(repository.list_drafts(user_id)) >= MAX_DRAFTS:
        flash(f"You can keep up to {MAX_DRAFTS} drafts. Delete one you no longer need first.", "warning")
        return redirect("/builder")

    source = request.form.get("source", "blank")
    data = empty_draft()
    title = clean_text(request.form.get("title"), 100)

    if source.startswith("v:") and source[2:].isdigit():

        version = repository.get_version(user_id, int(source[2:]))

        if not version:
            abort(404)

        earlier = repository.draft_for_version(user_id, version["version_id"])
        data = clean_data(earlier["data"]) if earlier else text_to_form(version.get("resume_text") or "")
        title = title or f"{version['label']} (edited)"[:100]

        if not earlier:
            flash("Your resume was read into the form. Please check every field: lines from a PDF are sometimes split differently.", "info")

    elif not data["name"]:
        data["name"] = clean_text(session.get("fullname"), 80)

    draft_id = repository.create_draft(user_id, title or f"My resume {date.today():%d %b %Y}", data,
                                       _template(request.form.get("template")))

    return redirect(f"/builder/{draft_id}" + ("?voice=1" if request.form.get("voice") == "1" else ""))


@builder.route("/builder/<int:draft_id>/delete", methods=["POST"])
@login_required
def delete(draft_id):

    _draft(draft_id)
    repository.delete_draft(session["user_id"], draft_id)
    flash("Draft deleted. Resume versions saved from it are kept.", "success")

    return redirect("/builder")


# =========================================
# Edit
# =========================================

def _form_view(draft, data):
    """Adds one empty row to empty repeating sections, so the form shows where to type."""

    view = {**data}

    if not view["skills"]:
        view["skills"] = [{"label": "", "items": ""}]

    for section, fields in ENTRY_FIELDS.items():
        if not view[section]:
            view[section] = [{field: "" for field in fields}]

    return view


@builder.route("/builder/<int:draft_id>", methods=["GET", "POST"])
@login_required
@rate_limit("builder_save", 60, 600)
def edit(draft_id):

    if not _ready():
        return _not_ready()

    draft = _draft(draft_id)
    user_id = session["user_id"]

    if request.method == "POST":

        action = request.form.get("action", "save")
        data = parse_form(request.form, keep_blank=True)
        title = clean_text(request.form.get("title"), 100) or draft["title"]
        template = _template(request.form.get("template"), draft["template"])
        anchor = ""

        # "add:projects" / "remove:projects:2" (works without JavaScript)

        parts = action.split(":")

        if parts[0] == "add" and len(parts) == 2 and parts[1] in ENTRY_FIELDS:
            if len(data[parts[1]]) < MAX_ENTRIES:
                data[parts[1]].append({field: "" for field in ENTRY_FIELDS[parts[1]]})
            anchor = parts[1]

        elif parts[0] == "add" and parts[1:] == ["skills"]:
            if len(data["skills"]) < MAX_SKILL_ROWS:
                data["skills"].append({"label": "", "items": ""})
            anchor = "skills"

        elif parts[0] == "remove" and len(parts) == 3 and parts[2].isdigit():
            section, index = parts[1], int(parts[2])
            if section in data and isinstance(data[section], list) and index < len(data[section]):
                del data[section][index]
            anchor = section

        repository.update_draft(user_id, draft_id, title, clean_data(data), template)

        if parts[0] in ("add", "remove"):
            # Show the new empty row (not stored until something is typed in it)
            return render_template("builder_edit.html", draft={**draft, "title": title, "template": template},
                                   data=data, doc=form_to_doc(data, template), check=checklist(data),
                                   templates=TEMPLATES, limits={"entries": MAX_ENTRIES, "skills": MAX_SKILL_ROWS},
                                   anchor=anchor)

        flash("Draft saved.", "success")
        return redirect(f"/builder/{draft_id}")

    data = draft["data"]

    return render_template("builder_edit.html", draft=draft, data=_form_view(draft, data),
                           doc=form_to_doc(data, draft["template"]), check=checklist(data), templates=TEMPLATES,
                           limits={"entries": MAX_ENTRIES, "skills": MAX_SKILL_ROWS}, anchor="",
                           voice=request.args.get("voice") == "1")


@builder.route("/builder/<int:draft_id>/autosave", methods=["POST"])
@login_required
def autosave(draft_id):
    """Saves the form while the user types and returns the live preview."""

    if rate_limited("builder_autosave", 300, 600):
        return jsonify({"error": "Too many saves. Please wait a moment."}), 429

    draft = _draft(draft_id)
    data = clean_data(parse_form(request.form))
    template = _template(request.form.get("template"), draft["template"])
    title = clean_text(request.form.get("title"), 100) or draft["title"]

    repository.update_draft(session["user_id"], draft_id, title, data, template)

    doc = form_to_doc(data, template)

    return jsonify({
        "saved": True,
        "html": render_template("builder_preview.html", doc=doc),
        "checklist": render_template("builder_checklist.html", check=checklist(data)),
    })


@builder.route("/builder/<int:draft_id>/assist", methods=["POST"])
@login_required
def ai_assist(draft_id):
    """AI writing help for one part of the form. Nothing is saved; the user decides."""

    if rate_limited("builder_assist", 20, 600):
        return jsonify({"error": "You asked for a lot of help in a short time. Please wait a few minutes."}), 429

    _draft(draft_id)

    data = parse_form(request.form, keep_blank=True)
    index = request.form.get("index", "0")

    result = assist(request.form.get("kind", ""), data, request.form.get("section", ""),
                    int(index) if index.isdigit() else -1)

    return jsonify(result)


@builder.route("/builder/<int:draft_id>/voice", methods=["POST"])
@login_required
def voice(draft_id):
    """
    Cleans one spoken answer for the voice mode: technical words spelled the resume way
    ("my sql" -> MySQL), spoken punctuation, and for a skills answer the skills we recognise.
    """

    if rate_limited("builder_voice", 300, 600):
        return jsonify({"error": "Too many requests. Please wait a moment."}), 429

    _draft(draft_id)

    text = (request.form.get("text") or "")[:3000]

    if request.form.get("kind") == "skills":
        return jsonify(spoken_skills(text))

    return jsonify({"text": normalize_spoken(text)})


# =========================================
# Download / finish
# =========================================

@builder.route("/builder/<int:draft_id>/export.<fmt>")
@login_required
def export(draft_id, fmt):

    if fmt not in ("pdf", "docx"):
        abort(404)

    draft = _draft(draft_id)
    doc = form_to_doc(draft["data"], _template(request.args.get("template"), draft["template"]))

    if fmt == "pdf":
        body, mime = _pdf(doc), "application/pdf"
    else:
        body, mime = doc_to_docx(doc), DOCX_MIME

    return Response(body, mimetype=mime,
                    headers={"Content-Disposition": f'attachment; filename="{_file_name(draft["data"], fmt)}"'})


@builder.route("/builder/<int:draft_id>/finish", methods=["POST"])
@login_required
@rate_limit("builder_finish", 10, 600)
def finish(draft_id):

    draft = _draft(draft_id)
    user_id = session["user_id"]
    data = draft["data"]
    check = checklist(data)

    if not check["can_finish"]:
        flash("Add your name, an email or phone number, and at least one of skills, education, projects or experience first.", "danger")
        return redirect(f"/builder/{draft_id}")

    doc = form_to_doc(data, draft["template"])
    pdf = _pdf(doc)

    os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
    file_name = _file_name(data, "pdf")
    path = os.path.join(Config.UPLOAD_FOLDER, f"{uuid.uuid4().hex[:8]}_{file_name}")

    with open(path, "wb") as file:
        file.write(pdf)

    label = clean_text(request.form.get("label"), 100) or draft["title"]
    version_id = repository.add_version(user_id, label, file_name, path, form_to_text(data))
    repository.set_draft_version(user_id, draft_id, version_id)

    flash(f"Saved \"{label}\" as a resume version. You can keep editing the draft at any time.", "success")

    return redirect(f"/builder/{draft_id}/done/{version_id}")


@builder.route("/builder/<int:draft_id>/done/<int:version_id>")
@login_required
def done(draft_id, version_id):

    draft = _draft(draft_id)
    version = repository.get_version(session["user_id"], version_id)

    if not version:
        abort(404)

    # Check the file we just made with the ATS File Check (in memory, nothing stored)

    report = None
    if version.get("file_path") and os.path.exists(version["file_path"]):
        with open(version["file_path"], "rb") as file:
            report = analyze_file(version["file_name"], file.read())

        # We made this PDF from typed text, so few words means a short resume, not a scanned image
        words = report["stats"].get("words", 0)
        for item in report["confirmed"]:
            if item["area"] == "Text extraction" and item["text"].startswith("Only "):
                item["area"] = "Length"
                item["text"] = (f"Your resume has {words} words. The Quality Check suggests about 300-800 words for a full "
                                "resume: add detail to your projects or experience if you can.")

    return render_template("resume_update_done.html", version=version, previous="",
                           saved_jobs=repository.list_saved_jobs(session["user_id"])[:5],
                           builder_draft=draft, ats_report=report, warnings=checklist(draft["data"])["warnings"])
