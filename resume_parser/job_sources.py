"""
Real job postings from public job APIs, cached in the job_postings table.

Sources:
- Remotive (remote jobs, no key needed). Remotive asks API users to link back to the
  original posting and to fetch rarely, so results are cached for CACHE_HOURS.
- Adzuna (India), only when ADZUNA_APP_ID and ADZUNA_APP_KEY are set.
  Adzuna returns a shortened description, so matches on Adzuna jobs are approximate.

No job is ever invented: if every source fails, the result is an empty list plus the errors.
"""

import html
import json
import logging
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from models.repository import _execute, _query

log = logging.getLogger("job_sources")

CACHE_HOURS = 6
MAX_PER_SOURCE = 40
TAG = re.compile(r"<[^>]+>")


def _clean_html(text):
    text = TAG.sub(" ", html.unescape(text or ""))
    return re.sub(r"\s+", " ", text).strip()


def _get_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": "ats-resume-analyzer", "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=12) as response:
        return json.loads(response.read().decode("utf-8"))


def _date(value):
    """ISO date (YYYY-MM-DD) or "" when the API does not give one."""
    value = (value or "")[:10]
    return value if re.match(r"^\d{4}-\d{2}-\d{2}$", value) else ""


def fetch_remotive(query):
    data = _get_json("https://remotive.com/api/remote-jobs?" + urllib.parse.urlencode({"search": query, "limit": MAX_PER_SOURCE}))
    return [{
        "source": "remotive", "external_id": str(j.get("id")), "title": j.get("title") or "",
        "company": j.get("company_name") or "", "location": j.get("candidate_required_location") or "",
        "employment_type": (j.get("job_type") or "").replace("_", " "), "description": _clean_html(j.get("description"))[:20000],
        "url": j.get("url") or "", "published_at": _date(j.get("publication_date")),
    } for j in (data.get("jobs") or [])[:MAX_PER_SOURCE] if j.get("id") and j.get("title")]


def adzuna_configured():
    return bool(os.getenv("ADZUNA_APP_ID", "").strip() and os.getenv("ADZUNA_APP_KEY", "").strip())


def fetch_adzuna(query, country="in"):
    params = {"app_id": os.getenv("ADZUNA_APP_ID", "").strip(), "app_key": os.getenv("ADZUNA_APP_KEY", "").strip(),
              "what": query, "results_per_page": MAX_PER_SOURCE, "content-type": "application/json"}
    data = _get_json(f"https://api.adzuna.com/v1/api/jobs/{country}/search/1?" + urllib.parse.urlencode(params))
    return [{
        "source": "adzuna", "external_id": str(j.get("id")), "title": _clean_html(j.get("title")),
        "company": (j.get("company") or {}).get("display_name") or "", "location": (j.get("location") or {}).get("display_name") or "",
        "employment_type": (j.get("contract_time") or "").replace("_", " "), "description": _clean_html(j.get("description"))[:20000],
        "url": j.get("redirect_url") or "", "published_at": _date(j.get("created")),
    } for j in (data.get("results") or []) if j.get("id") and j.get("title")]


def sources():
    names = ["remotive"]
    if adzuna_configured():
        names.append("adzuna")
    return names


FETCHERS = {"remotive": fetch_remotive, "adzuna": fetch_adzuna}


def normalize_query(query):
    return re.sub(r"\s+", " ", (query or "").strip().lower())[:100]


def _store(query, jobs):
    for j in jobs:
        _execute(
            """INSERT INTO job_postings (source, external_id, search_query, title, company, location, employment_type,
                                         description, url, published_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON DUPLICATE KEY UPDATE search_query = VALUES(search_query), title = VALUES(title), company = VALUES(company),
                   location = VALUES(location), employment_type = VALUES(employment_type), description = VALUES(description),
                   url = VALUES(url), published_at = VALUES(published_at), fetched_at = CURRENT_TIMESTAMP""",
            (j["source"], j["external_id"][:100], query, j["title"][:300], j["company"][:200], j["location"][:200],
             j["employment_type"][:60], j["description"], j["url"][:800], j["published_at"]))


def cached(query):
    since = datetime.now() - timedelta(hours=CACHE_HOURS)
    return _query("SELECT * FROM job_postings WHERE search_query = %s AND fetched_at >= %s ORDER BY published_at DESC",
                  (query, since))


def search(query, refresh=False):
    """
    Returns {"query", "jobs": [...], "errors": [...], "sources": [...], "from_cache": bool}.
    """

    query = normalize_query(query)
    if not query:
        return {"query": "", "jobs": [], "errors": [], "sources": sources(), "from_cache": False}

    rows = [] if refresh else cached(query)
    if rows:
        return {"query": query, "jobs": rows, "errors": [], "sources": sources(), "from_cache": True}

    errors = []
    for name in sources():
        try:
            _store(query, FETCHERS[name](query))
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as error:
            log.warning("Job source %s failed: %s", name, error)
            errors.append(f"{name.capitalize()} could not be reached right now.")

    return {"query": query, "jobs": cached(query), "errors": errors, "sources": sources(), "from_cache": False}


def get_posting(posting_id):
    return _query("SELECT * FROM job_postings WHERE posting_id = %s", (posting_id,), one=True)
