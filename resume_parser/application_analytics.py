"""
Application analytics, from the user's own application tracker rows.

Everything here is counted from real data. Insights describe what the
numbers show; they never claim that one thing caused another.
"""

from collections import Counter, OrderedDict
from datetime import date, datetime

SUBMITTED = ("applied", "interview", "offer", "rejected")
WAITING_DAYS = 14


def _day(value):
    if isinstance(value, datetime):
        return value.date()
    return value if isinstance(value, date) else None


def _month(value):
    d = _day(value)
    return d.strftime("%Y-%m") if d else None


def compute(rows, today=None):
    """
    rows: application dicts (status, applied_on, interview_on, created_at,
    version_label, company, job_title). Returns the analytics dict.
    """

    today = today or date.today()
    counts = Counter(r["status"] for r in rows)
    submitted = sum(counts[s] for s in SUBMITTED)
    reached_interview = counts["interview"] + counts["offer"]

    waiting = [r for r in rows if r["status"] == "applied"]
    waiting_long = [r for r in waiting if _day(r.get("applied_on")) and (today - _day(r["applied_on"])).days > WAITING_DAYS]

    upcoming = sorted(
        (r for r in rows if _day(r.get("interview_on")) and _day(r["interview_on"]) >= today),
        key=lambda r: _day(r["interview_on"])
    )

    # Monthly trend: applications by the month they were applied for (else added)
    months = OrderedDict()
    for r in sorted(rows, key=lambda r: _day(r.get("applied_on")) or _day(r.get("created_at")) or today):
        key = _month(r.get("applied_on")) or _month(r.get("created_at"))
        if key:
            months.setdefault(key, Counter())[r["status"]] += 1

    versions = Counter(r.get("version_label") or "Not recorded" for r in rows if r["status"] in SUBMITTED)

    version_outcomes = []
    for label, total in versions.most_common():
        group = [r for r in rows if (r.get("version_label") or "Not recorded") == label and r["status"] in SUBMITTED]
        interviews = sum(1 for r in group if r["status"] in ("interview", "offer"))
        version_outcomes.append({"label": label, "applications": total, "interviews": interviews})

    analytics = {
        "total": len(rows),
        "counts": {k: counts.get(k, 0) for k in ("saved", "applied", "interview", "offer", "rejected")},
        "submitted": submitted,
        "awaiting_response": len(waiting),
        "interview_rate": round(100 * reached_interview / submitted, 1) if submitted else None,
        "offer_rate": round(100 * counts["offer"] / submitted, 1) if submitted else None,
        "upcoming": upcoming[:8],
        "waiting_long": waiting_long,
        "months": [{"month": m, **{s: c.get(s, 0) for s in ("saved", "applied", "interview", "offer", "rejected")},
                    "total": sum(c.values())} for m, c in months.items()],
        "versions": version_outcomes,
    }

    analytics["insights"] = insights(analytics, today)

    return analytics


def insights(a, today):
    """
    Plain observations from the numbers. No causation is claimed.
    """

    notes = []

    if not a["total"]:
        return ["Add your applications to the tracker to see analytics."]

    if a["submitted"] < 5:
        notes.append(f"Only {a['submitted']} submitted application(s) so far: rates are not meaningful yet.")

    if a["interview_rate"] is not None and a["submitted"] >= 5:
        notes.append(f"{a['interview_rate']}% of your submitted applications reached the interview stage.")

    if a["waiting_long"]:
        notes.append(f"{len(a['waiting_long'])} application(s) have waited more than {WAITING_DAYS} days without a reply; a polite follow-up may help.")

    if a["upcoming"]:
        nxt = a["upcoming"][0]
        when = _day(nxt["interview_on"])
        notes.append(f"Next interview: {nxt['job_title']} at {nxt['company']} on {when.strftime('%d %b %Y')}. Practise in the Interview Simulator.")

    if len(a["versions"]) > 1:
        notes.append("Interview counts per resume version are shown below. This shows what happened, "
                     "not that one version caused more interviews: jobs and timing differ.")

    if a["counts"]["saved"] and not a["submitted"]:
        notes.append(f"You have {a['counts']['saved']} saved job(s) not applied to yet.")

    return notes
