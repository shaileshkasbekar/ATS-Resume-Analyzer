"""
One list of every tool, grouped by the steps of a job search.

Used by the sidebar, the "All tools" guide page (/tools) and the dashboard, so a
tool has the same name, icon and description everywhere.

Each tool:
    url     where it lives
    icon    Font Awesome icon name
    label   short name (sidebar)
    what    what it does, in one plain sentence
    need    what the user needs to have before using it
    match   other URL prefixes that belong to this tool (for the active sidebar item)
    nav     False = only on the guide page, not in the sidebar
"""

STAGES = [
    {
        "key": "home", "label": "Home", "intro": "",
        "tools": [
            {"url": "/dashboard", "icon": "fa-house", "label": "Dashboard",
             "what": "Your progress, your numbers and the next useful step.", "need": "Nothing"},
            {"url": "/action-center", "icon": "fa-list-check", "label": "Next Steps",
             "what": "Everything your saved results say you should do next, in one list.",
             "need": "At least one analysis"},
            {"url": "/tools", "icon": "fa-compass", "label": "All Tools Guide",
             "what": "What every tool does, when to use it and what you need.", "need": "Nothing"},
        ],
    },
    {
        "key": "resume", "label": "1 · Your resume",
        "intro": "Save your resume once, keep it up to date, and make sure it reads well.",
        "tools": [
            {"url": "/resumes", "icon": "fa-file-lines", "label": "My Resumes", "match": ["/resumes/compare"],
             "what": "Save versions of your resume. Every other tool can reuse them, and you can compare versions.",
             "need": "Your resume as PDF or Word"},
            {"url": "/builder", "icon": "fa-file-circle-plus", "label": "Resume Builder",
             "what": "Create a resume from scratch with a guided form, AI help with wording and a live preview. Download it as PDF or Word.",
             "need": "Nothing"},
            {"url": "/resumes/update", "icon": "fa-pen-to-square", "label": "Update with AI",
             "what": "Tell the AI what is new (a skill, project, internship or certificate). Review the suggested lines and save a new version.",
             "need": "A saved resume"},
            {"url": "/general-analyzer", "icon": "fa-magnifying-glass-chart", "label": "Quality Check",
             "match": ["/history/general"],
             "what": "Checks sections, contact details and writing quality. Works for any job.",
             "need": "Your resume file"},
            {"url": "/ats-lab", "icon": "fa-flask", "label": "ATS File Check",
             "what": "Checks whether ATS software can read your file: columns, tables, icons and reading order.",
             "need": "Your resume file"},
        ],
    },
    {
        "key": "match", "label": "2 · Match & improve",
        "intro": "Compare your resume with a job, then fix what is missing.",
        "tools": [
            {"url": "/job-match", "icon": "fa-handshake", "label": "Job Match", "match": ["/history/jd"],
             "what": "Scores your resume against a real job posting and explains every missing skill with evidence.",
             "need": "Your resume and a job description"},
            {"url": "/upload", "icon": "fa-bullseye", "label": "Role Check", "match": ["/history/ats"],
             "what": "Checks your resume against a typical role (for example Data Analyst) when you have no job posting.",
             "need": "Your resume"},
            {"url": "/pick/assistant", "icon": "fa-wand-magic-sparkles", "label": "Improve Resume",
             "match": ["/pick/assistant", "/assistant"],
             "what": "AI rewrite suggestions for one job. Accept, edit or reject each one.",
             "need": "A job match"},
            {"url": "/pick/optimize", "icon": "fa-file-pen", "label": "Build Tailored Resume",
             "match": ["/pick/optimize", "/optimize"],
             "what": "Creates a clean, ATS-friendly resume PDF for one job from your accepted suggestions.",
             "need": "A job match"},
        ],
    },
    {
        "key": "jobs", "label": "3 · Find jobs",
        "intro": "Find real openings and see which skills they ask for.",
        "tools": [
            {"url": "/discover", "icon": "fa-magnifying-glass", "label": "Job Discovery",
             "what": "Real job openings from job websites, sorted by how well your resume fits each one.",
             "need": "A saved resume (for the match %)"},
            {"url": "/skill-demand", "icon": "fa-chart-column", "label": "Skill Demand",
             "what": "Which skills real postings for a role ask for, and which of them your resume shows.",
             "need": "A job role to search"},
            {"url": "/jobs", "icon": "fa-bookmark", "label": "Saved Jobs",
             "what": "Job descriptions you saved, to reuse them and compare one resume with several jobs.",
             "need": "Nothing"},
        ],
    },
    {
        "key": "prepare", "label": "4 · Learn & prepare",
        "intro": "Close skill gaps and practise for the interview.",
        "tools": [
            {"url": "/roadmap", "icon": "fa-graduation-cap", "label": "Learning Roadmap",
             "what": "Your missing skills as tasks with free resources. Tick them off as you learn.",
             "need": "A job match"},
            {"url": "/pick/projects", "icon": "fa-lightbulb", "label": "Project Ideas",
             "match": ["/pick/projects", "/projects"],
             "what": "Portfolio project ideas that prove the skills a job asks for.",
             "need": "A job match"},
            {"url": "/interview-sim", "icon": "fa-microphone", "label": "Interview Practice",
             "what": "An AI interviewer asks one question at a time, with follow-ups, then gives you a report. You can answer by voice.",
             "need": "Nothing (a job match makes it personal)"},
            {"url": "/pick/interview", "icon": "fa-comments", "label": "Job-Specific Questions", "nav": False,
             "match": ["/pick/interview", "/interview/"],
             "what": "A set of interview questions written for one of your job matches, with feedback on each answer.",
             "need": "A job match"},
            {"url": "/company-prep", "icon": "fa-building", "label": "Company Prep",
             "what": "Preparation for one company and role. Facts from the job posting are kept apart from AI practice.",
             "need": "Company and role (job posting recommended)"},
            {"url": "/github", "icon": "fa-code", "label": "GitHub Portfolio",
             "what": "Checks your public GitHub projects: technologies, missing READMEs, what to pin.",
             "need": "Your GitHub username"},
        ],
    },
    {
        "key": "apply", "label": "5 · Apply & track",
        "intro": "Keep track of your applications and learn from the results.",
        "tools": [
            {"url": "/applications", "icon": "fa-briefcase", "label": "Applications",
             "match": ["/applications/new", "/applications/"],
             "what": "A board of where you applied: to apply, applied, interview, offer, rejected.",
             "need": "Nothing"},
            {"url": "/applications/analytics", "icon": "fa-chart-line", "label": "Application Analytics",
             "what": "Your interview rate, waiting applications and monthly trend.",
             "need": "Some applications in the tracker"},
        ],
    },
    {
        "key": "ai", "label": "AI assistant", "intro": "",
        "tools": [
            {"url": "/agent", "icon": "fa-robot", "label": "Career Agent",
             "what": "Type a goal in your own words; AI agents decide which tools to run and give you one answer.",
             "need": "A saved resume or a resume file"},
        ],
    },
    {
        "key": "account", "label": "Account", "intro": "",
        "tools": [
            {"url": "/history", "icon": "fa-clock-rotate-left", "label": "History",
             "what": "All your past analyses, with search and PDF downloads.", "need": "Nothing"},
            {"url": "/settings", "icon": "fa-gear", "label": "Settings",
             "what": "Your name, password and preferences.", "need": "Nothing"},
        ],
    },
]


def active_url(path):
    """
    The url of the sidebar tool the current page belongs to (longest matching prefix wins).
    """

    best, best_len = None, -1

    for stage in STAGES:
        for tool in stage["tools"]:
            for prefix in [tool["url"]] + tool.get("match", []):
                hit = path == prefix or (prefix != "/" and path.startswith(prefix.rstrip("/") + "/")) \
                    or (prefix.endswith("/") and path.startswith(prefix))
                if hit and len(prefix) > best_len:
                    best, best_len = tool["url"], len(prefix)

    # Tools that are not in the sidebar highlight their nearest sidebar neighbour
    if best == "/pick/interview":
        best = "/interview-sim"

    return best


def tool(url):
    for stage in STAGES:
        for t in stage["tools"]:
            if t["url"] == url:
                return t
    return None
