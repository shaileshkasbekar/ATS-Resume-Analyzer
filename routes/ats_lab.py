"""
ATS Compatibility Lab page. The uploaded file is analysed in memory and not stored.
"""

from flask import Blueprint, flash, redirect, render_template, request

from resume_parser.ats_lab import analyze_file
from resume_parser.document_reader import has_valid_signature, is_supported
from security import login_required, rate_limit

ats_lab = Blueprint("ats_lab", __name__)


@ats_lab.route("/ats-lab", methods=["GET", "POST"])
@login_required
@rate_limit("ats_lab", 10, 600)
def lab():

    if request.method == "POST":

        upload = request.files.get("resume")

        if not upload or not upload.filename:
            flash("Please choose your resume file.", "danger")
            return redirect("/ats-lab")

        if not is_supported(upload.filename):
            flash("Please upload a PDF or Word (.docx) file.", "danger")
            return redirect("/ats-lab")

        data = upload.read()

        if not has_valid_signature(upload.filename, data[:8]):
            flash("This file is damaged or not a real PDF / Word file.", "danger")
            return redirect("/ats-lab")

        return render_template("ats_lab.html", report=analyze_file(upload.filename, data), filename=upload.filename)

    return render_template("ats_lab.html", report=None)
