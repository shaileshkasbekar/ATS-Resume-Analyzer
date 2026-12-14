import logging
import os

from flask import Flask, redirect, flash, request, render_template, session, g

from config import Config
from security import init_security

from routes.auth import auth
from routes.upload import upload
from routes.dashboard import dashboard
from routes.history import history
from routes.general_analyzer import general_analyzer
from routes.job_match import job_match
from routes.assistant import assistant
from routes.reports import reports
from routes.versions import versions
from routes.jobs import jobs
from routes.career import career
from routes.workspace import workspace
from routes.applications import applications
from routes.writer import writer
from routes.admin import admin, is_admin, load_registered_skills
from routes.agent import agent
from routes.ats_lab import ats_lab
from routes.interview_sim import interview_sim
from routes.github import github
from routes.discover import discover
from routes.guide import guide
from routes.resume_update import resume_update
from routes.builder import builder
from routes.public_guides import GUIDES, public_guides
from routes.password_reset import password_reset
from navigation import STAGES as NAV_STAGES, active_url as nav_active_url


# One log format for the whole app (shown in the hosting logs)

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

app = Flask(__name__)

app.config.from_object(Config)

if not app.config["SECRET_KEY"]:
    raise ValueError("SECRET_KEY not found in .env")

os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)

init_security(app)

for blueprint in (auth, upload, dashboard, history, general_analyzer, job_match,
                  assistant, reports, versions, jobs, career, workspace,
                  applications, writer, admin, agent, ats_lab, interview_sim, github, discover, guide, resume_update, builder, public_guides, password_reset):
    app.register_blueprint(blueprint)


# Skills added to job roles in the database are recognised everywhere

load_registered_skills()


@app.context_processor
def _layout_values():
    # Only needed for the sidebar; must never break a page (e.g. error pages)

    if "user_id" not in session:
        return {"show_admin": False, "nav_stages": NAV_STAGES, "nav_active": None, "site_url": site_url()}

    if "show_admin" not in g:

        try:
            g.show_admin = is_admin()
        except Exception:
            g.show_admin = False

    return {"show_admin": g.show_admin, "nav_stages": NAV_STAGES, "nav_active": nav_active_url(request.path),
            "site_url": site_url()}


def site_url():
    """
    The public address (APP_URL in .env when online), without a trailing slash.
    """

    # APP_URL if set; on Render its own public address; else the address of this request
    return (os.getenv("APP_URL") or os.getenv("RENDER_EXTERNAL_URL") or request.host_url).rstrip("/")


@app.route("/")
def home():

    # Logged-in users go to their dashboard; everyone else (and Google)
    # sees the public homepage

    if "user_id" in session:
        return redirect("/dashboard")

    return render_template("index.html", site_url=site_url(), guides=GUIDES,
                           google_verification=os.getenv("GOOGLE_SITE_VERIFICATION", ""))


@app.route("/health")
def health():

    # For the hosting service: is the app running and the database reachable?

    from models.database import get_db_connection

    try:
        get_db_connection().close()
        return {"status": "ok"}
    except Exception:
        return {"status": "database unavailable"}, 503


@app.route("/robots.txt")
def robots():

    lines = [
        "User-agent: *",
        "Allow: /$",
        "Allow: /login",
        "Allow: /register",
        "Allow: /guides",
        # Private pages (they need a login anyway). Shared report links are NOT blocked here:
        # they send "noindex" instead, which Google can only see if it may read the page.
        "Disallow: /dashboard",
        "Disallow: /history",
        "Disallow: /report/",
        "Disallow: /agent",
        "Disallow: /resumes",
        "Disallow: /builder",
        "Disallow: /job-match",
        "Disallow: /applications",
        "Disallow: /settings",
        "Disallow: /admin",
        "Disallow: /reset-password/",
        f"Sitemap: {site_url()}/sitemap.xml",
    ]

    return app.response_class("\n".join(lines) + "\n", mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap():

    pages = [("/", None), ("/guides", None), ("/register", None), ("/login", None)]
    pages += [(f"/guides/{g['slug']}", g["updated"].isoformat()) for g in GUIDES]

    urls = "".join(
        f"<url><loc>{site_url()}{path}</loc>" + (f"<lastmod>{changed}</lastmod>" if changed else "") + "</url>"
        for path, changed in pages
    )

    xml = ('<?xml version="1.0" encoding="UTF-8"?>'
           f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>')

    return app.response_class(xml, mimetype="application/xml")


# =========================================
# Error pages
# =========================================

@app.after_request
def _robots_header(response):
    # Shared report links and error pages must never appear in search results
    if request.path.startswith(("/shared/", "/reset-password/", "/forgot-password")) or response.status_code >= 400:
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


@app.errorhandler(413)
def file_too_large(error):
    flash("File is too large. Maximum size is 5 MB.", "danger")
    return redirect(request.path)


@app.errorhandler(400)
def bad_request(error):
    return render_template("error.html", code=400, message="The request was invalid or your session expired. Please go back and try again."), 400


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", code=404, message="This page does not exist, or you do not have access to it."), 404


@app.errorhandler(500)
def server_error(error):
    return render_template("error.html", code=500, message="Something went wrong on our side. Please try again."), 500


if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "1") == "1")
