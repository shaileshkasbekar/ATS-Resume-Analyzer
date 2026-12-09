"""
GitHub portfolio analysis using the official GitHub REST API (public data only).

Honesty rules:
- Owning a repository is not proof of writing all of it, so skills are shown as
  "seen in your repositories", never "proven".
- A skill missing from GitHub does not disprove a resume claim (work can be private).
"""

import base64
import json
import logging
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from resume_parser.skill_extractor import extract_skills

log = logging.getLogger("github_portfolio")

API = "https://api.github.com"
MAX_REPOS = 10
USERNAME = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")

DISCLAIMER = ("Based on public repositories only. Owning a repository does not prove you wrote all of it, "
              "and private or team work is not visible here, so a skill missing on GitHub does not mean "
              "your resume claim is wrong.")


class GitHubError(Exception):
    """A message that is safe to show to the user."""


def valid_username(name):
    return bool(USERNAME.match(name or ""))


def _get(path, params=None):
    """
    GET from the GitHub API. Returns (data, remaining_rate_limit).
    """

    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "ats-resume-analyzer",
               "X-GitHub-Api-Version": "2022-11-28"}

    token = os.getenv("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=10) as response:
            remaining = response.headers.get("X-RateLimit-Remaining")
            return json.loads(response.read().decode("utf-8")), int(remaining) if remaining and remaining.isdigit() else None

    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise GitHubError("GitHub user or repository not found.")
        if error.code in (403, 429):
            raise GitHubError("GitHub rate limit reached. Please try again later.")
        log.warning("GitHub API error %s for %s", error.code, path)
        raise GitHubError("GitHub did not answer correctly. Please try again later.")

    except (urllib.error.URLError, TimeoutError, ValueError):
        log.warning("GitHub API unreachable for %s", path)
        raise GitHubError("Could not reach GitHub. Please try again later.")


def fetch_profile(username):
    """
    Public profile, the top repositories (by stars, then recent activity),
    their languages and README text. Uses about 2 + 2 * MAX_REPOS requests.
    """

    if not valid_username(username):
        raise GitHubError("That is not a valid GitHub username.")

    user, _ = _get(f"/users/{username}")
    repos, remaining = _get(f"/users/{username}/repos", {"per_page": 100, "sort": "pushed", "type": "owner"})

    own = [r for r in repos if not r.get("fork") and not r.get("archived")]
    own.sort(key=lambda r: (r.get("stargazers_count", 0), r.get("pushed_at") or ""), reverse=True)

    result = []

    for repo in own[:MAX_REPOS]:

        item = {
            "name": repo.get("name"), "url": repo.get("html_url"), "description": repo.get("description") or "",
            "language": repo.get("language"), "stars": repo.get("stargazers_count", 0),
            "topics": repo.get("topics") or [], "pushed_at": (repo.get("pushed_at") or "")[:10],
            "languages": [], "readme": "",
        }

        # Stop the extra calls early instead of failing when the rate limit is nearly used up
        if remaining is not None and remaining < 5:
            result.append(item)
            continue

        try:
            languages, remaining = _get(f"/repos/{username}/{repo['name']}/languages")
            item["languages"] = list(languages)[:8]
            readme, remaining = _get(f"/repos/{username}/{repo['name']}/readme")
            if readme.get("encoding") == "base64":
                item["readme"] = base64.b64decode(readme.get("content", "")).decode("utf-8", "replace")[:6000]
        except GitHubError:
            pass   # no README (404) or a temporary error: keep what we have

        result.append(item)

    return {
        "username": user.get("login", username), "name": user.get("name") or "", "url": user.get("html_url"),
        "public_repos": user.get("public_repos", 0), "followers": user.get("followers", 0),
        "repos": result, "forks_skipped": len(repos) - len(own), "rate_limited": remaining is not None and remaining < 5,
    }


def analyze(profile, resume_text="", target_skills=None):
    """
    profile: output of fetch_profile. target_skills: skill names of the target job (optional).
    Everything is computed from the fetched data; nothing is guessed.
    """

    repos = []

    for repo in profile["repos"]:

        text = " ".join([repo["name"].replace("-", " ").replace("_", " "), repo["description"],
                         " ".join(repo["topics"]), " ".join(repo["languages"]), repo["readme"]])
        skills = sorted(set(extract_skills(text)) - {"GitHub"})   # every repo "mentions" GitHub

        problems = []
        if not repo["readme"]:
            problems.append("No README: add what it does, how to run it and a screenshot.")
        elif len(repo["readme"]) < 300:
            problems.append("README is very short: explain the problem, features and setup.")
        if not repo["description"]:
            problems.append("No description on GitHub.")
        if not repo["topics"]:
            problems.append("No topics: add a few so recruiters can see the tech stack.")

        relevant = sorted(set(s.lower() for s in skills) & set(s.lower() for s in (target_skills or [])))

        quality = 100 - 30 * (not repo["readme"]) - 15 * (0 < len(repo["readme"]) < 300) \
            - 15 * (not repo["description"]) - 10 * (not repo["topics"])

        repos.append({**{k: repo[k] for k in ("name", "url", "description", "language", "stars", "pushed_at")},
                      "skills": skills, "problems": problems, "relevant": relevant, "quality": quality})

    seen = sorted({s for r in repos for s in r["skills"]}, key=str.lower)
    seen_lower = {s.lower() for s in seen}

    resume_skills = sorted(set(extract_skills(resume_text))) if resume_text else []
    claims = [{"skill": s, "status": "seen" if s.lower() in seen_lower else "not_seen"} for s in resume_skills]

    showcase = sorted(repos, key=lambda r: (len(r["relevant"]), r["quality"], r["stars"]), reverse=True)[:3]

    return {
        "username": profile["username"], "name": profile["name"], "url": profile["url"],
        "public_repos": profile["public_repos"], "analysed": len(repos), "forks_skipped": profile["forks_skipped"],
        "rate_limited": profile["rate_limited"],
        "repos": repos, "skills_seen": seen, "claims": claims,
        "showcase": [r["name"] for r in showcase if r["quality"] >= 50 or r["relevant"]],
        "target_skills": list(target_skills or []),
        "missing_for_target": [s for s in (target_skills or []) if s.lower() not in seen_lower],
        "disclaimer": DISCLAIMER,
    }
