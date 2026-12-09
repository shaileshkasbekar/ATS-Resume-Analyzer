"""
Job recommendations and skill demand, computed only from real fetched postings.

- recommend(): rule-based match % for each posting (same engine as Job Match, AI off),
  matched / missing skills and a short explanation.
- skill_demand(): how many of the fetched postings mention each skill. This is a count over
  a sample of postings from the connected APIs, not a market-wide statistic.
"""

from datetime import date

from models.repository import _execute, _query
from resume_parser.job_matcher import run_job_match
from resume_parser.job_requirements import extract_requirements
from resume_parser.skill_extractor import extract_skills, find_skill_evidence

MIN_DESCRIPTION = 150
SMALL_SAMPLE = 15


def _short(m):
    return m.get("requirement") or m.get("name") or ""


def match_posting(resume_text, posting):
    """
    Returns {score, matched, missing, explanation, approximate} or None if the posting
    has too little text to judge.
    """

    description = posting.get("description") or ""
    if len(description) < MIN_DESCRIPTION:
        return None

    requirements = extract_requirements(description, posting.get("title", ""), posting.get("company", ""), use_ai=False)
    if not requirements.get("mandatory_skills") and not requirements.get("preferred_skills"):
        return None

    result = run_job_match(resume_text, requirements, use_ai=False)
    items = result["mandatory"] + result["preferred"]

    matched = [_short(m) for m in items if m["status"] == "matched"]
    missing_required = [_short(m) for m in result["mandatory"] if m["status"] == "missing"]
    missing_preferred = [_short(m) for m in result["preferred"] if m["status"] == "missing"]

    parts = [f"You match {len(matched)} of {len(items)} skills this posting lists."]
    if missing_required:
        parts.append("Missing required: " + ", ".join(missing_required[:4]) + ".")
    if result["experience"]["required_text"]:
        parts.append(f"Experience asked: {result['experience']['required_text']}.")

    return {
        "score": result["score"], "matched": matched, "missing": missing_required + missing_preferred,
        "missing_required": missing_required, "explanation": " ".join(parts),
        # Adzuna only returns a shortened description, so the skill list may be incomplete
        "approximate": posting.get("source") == "adzuna",
        "requirements": requirements,
    }


def recommend(resume_text, postings, limit=20):
    """
    Postings sorted by match %. Postings too short to judge are counted, not hidden silently.
    """

    out, skipped = [], 0

    for posting in postings:
        match = match_posting(resume_text, posting)
        if match is None:
            skipped += 1
            continue
        out.append({"posting": posting, **match})

    out.sort(key=lambda r: r["score"], reverse=True)

    return {"results": out[:limit], "judged": len(out), "skipped": skipped}


# ---------------- Skill demand ----------------

def count_skills(postings):
    """
    {skill: number of postings mentioning it}, over postings with a usable description.
    """

    counts, total = {}, 0

    for p in postings:
        text = f"{p.get('title', '')}\n{p.get('description') or ''}"
        if len(text) < MIN_DESCRIPTION:
            continue
        total += 1
        for skill in set(extract_skills(text)):
            counts[skill] = counts.get(skill, 0) + 1

    return counts, total


def level(share):
    return "high" if share >= 0.30 else ("medium" if share >= 0.10 else "low")


def save_snapshot(query, counts, total, source_names, today=None):
    today = today or date.today()
    for skill, n in counts.items():
        _execute(
            """INSERT INTO skill_demand_snapshots (search_query, skill, postings_with_skill, postings_total, sources, taken_on)
               VALUES (%s, %s, %s, %s, %s, %s)
               ON DUPLICATE KEY UPDATE postings_with_skill = VALUES(postings_with_skill),
                   postings_total = VALUES(postings_total), sources = VALUES(sources)""",
            (query, skill[:100], n, total, ",".join(source_names)[:100], today))


def previous_snapshot(query, today=None):
    """{skill: share} from the most recent earlier day, plus that day (or None)."""

    today = today or date.today()
    day = _query("SELECT MAX(taken_on) AS d FROM skill_demand_snapshots WHERE search_query = %s AND taken_on < %s",
                 (query, today), one=True)
    if not day or not day["d"]:
        return {}, None

    rows = _query("SELECT skill, postings_with_skill, postings_total FROM skill_demand_snapshots "
                  "WHERE search_query = %s AND taken_on = %s", (query, day["d"]))
    return {r["skill"].lower(): r["postings_with_skill"] / r["postings_total"] for r in rows if r["postings_total"]}, day["d"]


def skill_demand(postings, resume_text="", previous=None, top=25):
    """
    Returns {total, small_sample, skills: [{skill, count, share, level, trend, evidence, priority}]}.
    trend is only given when an earlier snapshot exists (change of 5+ percentage points).
    """

    counts, total = count_skills(postings)

    resume_skills = extract_skills(resume_text) if resume_text else []
    evidence = find_skill_evidence(resume_text, resume_skills) if resume_skills else {}

    skills = []

    for skill, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))[:top]:

        share = n / total
        lvl = level(share)

        trend = None
        if previous is not None and skill.lower() in previous:
            delta = share - previous[skill.lower()]
            trend = "up" if delta >= 0.05 else ("down" if delta <= -0.05 else "steady")
        elif previous:
            trend = "new"

        status = evidence.get(skill.lower(), "missing") if resume_text else None

        if status is None:
            priority = None
        elif status == "missing":
            priority = {"high": "high", "medium": "medium"}.get(lvl, "low")
        elif status == "listed":
            priority = "medium" if lvl == "high" else "low"
        else:
            priority = "done"

        skills.append({"skill": skill, "count": n, "share": round(share * 100), "level": lvl,
                       "trend": trend, "evidence": status, "priority": priority})

    return {"total": total, "small_sample": total < SMALL_SAMPLE, "skills": skills}
