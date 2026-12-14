"""
Public resume guides (/guides): articles anyone can read without an account.

They give Google real content to index (the tools themselves need a login), and each
one answers a question students actually search for. The text of each guide lives in
templates/guides/<slug>.html; this list holds its title, search description and date.
"""

import os
import re
from datetime import date

from flask import Blueprint, abort, render_template

public_guides = Blueprint("public_guides", __name__)

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

GUIDES = [
    {
        "slug": "ats-friendly-resume",
        "title": "How to make an ATS-friendly resume",
        "description": "A practical checklist to make your resume readable by applicant tracking systems (ATS): "
                       "file type, one-column layout, standard headings, contact details and skills with evidence.",
        "summary": "File type, layout, headings and skills: what an ATS can read, and what it gets wrong.",
        "updated": date(2026, 12, 15),
    },
    {
        "slug": "match-resume-to-job-description",
        "title": "How to match your resume to a job description",
        "description": "Find the required skills in a job posting, check which ones your resume really shows, and "
                       "rewrite your project and experience lines with the job's own keywords, honestly.",
        "summary": "Read the posting like an ATS, find your gaps, and use the job's keywords without stuffing.",
        "updated": date(2026, 12, 15),
    },
    {
        "slug": "resume-format-for-freshers",
        "title": "Resume format for freshers in India",
        "description": "A one-page resume format for freshers and final-year students in India: which sections to "
                       "include, in what order, what to leave out, and a simple template to follow.",
        "summary": "Sections, order and length for a first resume, with a template you can copy.",
        "updated": date(2026, 12, 15),
    },
]

BY_SLUG = {g["slug"]: g for g in GUIDES}


def _minutes(slug):
    """Reading time from the guide's own text (about 200 words per minute)."""

    with open(os.path.join(HERE, "templates", "guides", f"{slug}.html"), encoding="utf-8") as file:
        words = len(re.sub(r"<[^>]+>|\{[{%#].*?[}%#]\}", " ", file.read()).split())

    return max(1, round(words / 200))


for _guide in GUIDES:
    _guide["minutes"] = _minutes(_guide["slug"])


@public_guides.route("/guides")
def index():
    return render_template("guides_index.html", guides=GUIDES)


@public_guides.route("/guides/<slug>")
def guide(slug):

    item = BY_SLUG.get(slug)

    if not item:
        abort(404)

    others = [g for g in GUIDES if g["slug"] != slug]

    return render_template("guide.html", guide=item, others=others)
