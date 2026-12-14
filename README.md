# ATS Resume Analyzer

An AI-powered web app that checks how well a resume fits a job, the way an Applicant Tracking System (ATS) would, and then tells the candidate exactly what to fix and what to learn.

It combines a **rule-based scoring engine** (skill matching, weights, technology paths, evidence) with an **LLM review** (Groq), so scores are explainable and not just an AI guess.

![Python](https://img.shields.io/badge/Python-3.13-blue)
![Flask](https://img.shields.io/badge/Flask-3.1-black)
![MySQL](https://img.shields.io/badge/MySQL-8-orange)
![Groq](https://img.shields.io/badge/AI-Groq-purple)

---

## Features

### 🤖 Career Agent (Agentic AI)
- Type a goal ("How well do I match this job and what should I learn first?") and a **LangGraph** workflow takes over:
  load memory → **planner** decides which agents are needed → agents run → final answer → save memory
- Seven specialist agents: **Resume Analysis, Job Matching, Skill Gap Analysis, Resume Improvement, Career Roadmap**,
  plus **Job Market** (real postings and skill demand) and **Career Mentor** (progress across interviews, GitHub, roadmap), which run only when the goal asks for them
- Each agent is a **Groq function-calling loop**: the LLM chooses tools, reads the results, fixes its own mistakes
  (e.g. runs a job match when a tool says one is needed) and decides when it is done (max 6 steps)
- 21 tools wrap the existing tested engines, so scores still come from the rule engine, never from the LLM
- **Long-term memory** per user (target role, skills, gaps, goal) is recalled in the next run
- **Execution trace**: every planner decision, LLM decision and tool call (input, output, time, errors) is saved and shown
- Works without AI too: the same tools run in a fixed order, so the user still gets results
- Code: `agents/` (tools, llm loop, specialists, graph, memory, tracking), page: `/agent`, tables: `database/upgrade_v7.sql`

### 🧭 Guided experience
- **Sidebar organised by the job-search journey:** Your resume → Match & improve → Find jobs → Learn & prepare → Apply & track
  (one list in `navigation.py` feeds the sidebar, the guide page and the dashboard)
- **Job-search journey checklist** on the dashboard: 8 steps worked out from your own data, with the next step highlighted
- **All Tools Guide** (`/tools`): what each tool does, what you need first, and which tools are not ready for you yet
- Every page that needs something first explains how the tool works and links to the step that comes before it

### 🧱 Resume Builder (`/builder`)
- Create a resume **from scratch** with a guided form (contact, education, skills, projects, experience,
  certificates, achievements, summary), or start from any saved version to edit it
- **Fill it by voice**: the page asks one question at a time (on screen and read aloud) and writes each spoken answer
  into the right field: contact details, education, skills, projects, experience, certificates, achievements, summary.
  Spoken commands: "skip", "back", "repeat", "stop", and "done" for long answers. Technical words are spelled the
  resume way ("my sql" -> MySQL, "C plus plus" -> C++); words it does not recognise are asked about, never added
  silently. Uses the browser's speech recognition (Chrome / Edge); the server only receives text
- **Live preview** while you type; drafts are saved automatically (table `resume_drafts`, `database/upgrade_v9.sql`)
- **AI writing help**: turns your own notes into bullet points and writes a summary from your own resume. The same
  checks as Update with AI apply: invented numbers become [add real number], claims and tools you did not mention are
  flagged, and nothing is used until you click "Use this". Without AI, your notes are tidied into bullets instead
- The 4 ATS-friendly designs, **PDF and Word (.docx)** downloads (`docx_export.py`, no extra library)
- "Save to My Resumes" creates a normal resume version, then runs the ATS File Check on the new PDF
- Every saved version can also be downloaded as Word, and opened in the builder

### ✏️ Update Resume with AI (`/resumes/update`)
- Tell the AI what is new in your own words (typed or spoken): a skill, project, internship, certificate, or what to improve
- It suggests resume lines in the right section; you edit, untick or approve each one, then save a **new version** (clean PDF)
- Checked in code: skills must come from your message, invented numbers become [add real number], claims you did not make
  ("concurrently", "scalable", ...) and unmentioned technologies are flagged, rewritten lines must exist in your resume
- Connected: roadmap tasks for the skills you add are ticked off, and the next steps offer a re-match and a version comparison

### 🚀 Career intelligence modules
- **Job Discovery** (`/discover`): real postings from Remotive (and Adzuna India when keys are set), ranked by
  match % with your resume using the Job Match rules; matched and missing skills, a short explanation, and
  "Save job" / "Save and track" into Saved Jobs and the Applications tracker. Results are cached for 6 hours.
  Missing fields are shown as "not provided"; nothing is invented if a source is down.
- **Skill Demand** (`/skill-demand`): share of the fetched postings that mention each skill (with the sample
  size), whether your resume shows it, a learning priority, and a trend once the same role was checked on an
  earlier day. It describes the fetched sample, not the whole market.
- **AI Interview Simulator** (`/interview-sim`): technical, HR, DSA, project, behavioural or company interviews;
  one question at a time with follow-ups, optional voice answers (browser speech recognition), per-answer
  feedback and a final report (averages and weak questions computed in code), saved in history.
- **Company Prep** (`/company-prep`): requirements verified from the job description you paste, kept separate
  from AI-generated practice questions, which are labelled as not verified.
- **GitHub Portfolio** (`/github`): public repositories via the official GitHub API: technologies seen,
  README / description / topic problems, relevance to a saved job, resume skills seen or not seen on GitHub,
  repositories to pin. Owning a repository is not treated as proof of skill.
- **ATS Compatibility Lab** (`/ats-lab`): inspects the file itself (columns, tables, text boxes, images, header
  contact details, icon fonts, reading order, date formats); confirmed issues are kept apart from potential ones.
  The file is analysed in memory and not stored.
- **Application Analytics** (`/applications/analytics`): status counts, interview and offer rates, waiting
  applications, monthly trend and results per resume version, with notes that counts show correlation only.

### 🎯 ATS analysis for a job role
- 11 job roles (Backend, Frontend, Full Stack, Java, Python, Data Analyst, Data Scientist, ML Engineer, DevOps, Android, Software Tester)
- **Technology paths**: a Java backend developer is not penalized for not knowing Node.js — the engine detects the candidate's strongest path and scores against it
- **Skill evidence**: skills used in projects or experience get full credit; skills that are only listed get partial credit
- Weighted core / supporting / optional skills, per-group breakdown
- Hybrid score: rule-based engine + AI relevance, experience and project review

### 🤝 Job description match (primary feature)
- Paste a job posting, upload it as PDF/TXT, or pick a predefined role
- Requirements extracted into mandatory / preferred skills (with "A or B" alternatives), experience, education, certifications, responsibilities and soft skills
- Every requirement is labelled exact / alias / semantic / missing, with the resume line that proves it
- **Job Match Score** with every component and every lost point explained (versioned formula in `resume_parser/scoring_config.py`)
- AI output is validated: requirements must appear in the posting, evidence quotes must appear in the resume, and instructions hidden inside documents are ignored

### ✨ AI resume improvement assistant
- Rewrite suggestions for the summary, experience and project bullets, aimed at the target job
- Each shows the original, the improved version (editable), the reason, the job requirement and the evidence
- Accept or reject each suggestion; the original resume is never changed
- Guard rails in code: the original must exist in the resume, rewrites cannot add skills the bullet never had, invented numbers become **[add real number]**

### 📄 Job-specific optimized resume
- Builds a tailored resume from your resume + accepted suggestions
- Templates: Classic, Modern, Technical, Fresher — one column, standard headings, selectable text
- Preview, download as PDF, or save as a new resume version

### 🗂️ Resume versions, saved jobs, multi-job comparison
- Keep labelled resume versions; compare two versions side by side (skills added/removed, changed bullets)
- Against a saved job, see **which edits changed the score and by how much**
- Save job descriptions once (requirements extracted and stored), edit, reuse, and compare one resume against several jobs: common skills, gaps shared by several jobs, suggested roles

### 🎓 Learning roadmap, project ideas, mock interview
- Roadmap from missing requirements (required first) with objectives, exercises, project extensions and progress tracking
- Project recommendations that prove missing skills and avoid duplicating existing projects
- Mock interview: technical, project, skill, behavioral and HR questions, answer feedback (relevance, correctness, clarity, completeness, examples), optional voice input

### ✍️ Resume quality check
- Section detection from real headings, contact info, LinkedIn / GitHub, length
- Writing quality: impact numbers, action verbs, weak phrases, pronouns, repetition, vague bullets
- Adapts to experience level (freshers are not penalized for no work history)
- **Confirmed vs potential issues**, including PDF reading problems (unreadable icons, multi-column layouts)

### 📊 Dashboard, history and reports
- Real statistics and charts: job match history, most frequently missing skills, skills demonstrated vs required, roadmap progress
- History with search, filters (type, role/job), sorting and pagination
- Professional **PDF reports** for every analysis and the learning roadmap

### 🧾 Applications, writing tools and sharing
- **Application tracker:** board with To apply / Applied / Interview / Offer / Rejected, dates, notes, link to the posting and the resume version you sent; upcoming interviews shown on top
- **Cover letter and LinkedIn writer:** drafts built only from your resume; sentences that claim skills you don't have are removed and invented numbers become [add real number]
- **Share link:** a read-only link to one report for a mentor or teacher; the owner can turn it off anytime
- **Weekly email reminders** for open roadmap tasks (opt-in in Settings; needs SMTP settings, see `tools/reminders.py`)
- **Admin page** (emails listed in `ADMIN_EMAILS`): add roles, skill groups and skills from the browser

### 🖥️ Files and interface
- Resumes and job descriptions as **PDF or Word (.docx)**; scanned PDFs are read with OCR when Tesseract is installed
- Your resume and the job description side by side, with matched / partial / missing skills highlighted
- Light / dark / system theme switch, toast messages, step-by-step progress while analysing, keyboard shortcuts (press `?`)

### 🔒 Security
- Password hashing, login rate limiting, CSRF protection on every form, secure session cookies
- **Strong password rules** for new passwords (`password_rules.py`): length, upper and lower case, a number, a special
  character, no common passwords, no runs like 1234, not the user's name or email; live checklist on the page
- **Forgot password:** one-time reset links by email (Brevo HTTPS API or SMTP, `mailer.py`), valid 30 minutes,
  only a hash stored, the same answer for unknown emails (`routes/password_reset.py`)
- Every record is checked against the logged-in user; resumes are stored outside the public folder
- File type checks (real PDF signature), size limit, safe handling of broken PDFs
- Uploaded documents are treated as untrusted: instructions inside them are ignored and AI output is validated

---

## How the ATS score works

```
Resume PDF ──► text (PyMuPDF) ──► sections (headings) ──► skills + evidence
                                                              │
            Role skills (MySQL: groups, weights, paths) ──────┤
                                                              ▼
                                               Rule-based engine
                                    common skills 40%  +  best technology path 60%
                                                              │
                         AI review (Groq) ────────────────────┤
                                                              ▼
       Final score = rule 40% + AI relevance 25% + experience 15% + projects 10% + path strength 10%
```

If the AI is unavailable, the app still works and shows the rule-based score.

---

## Tech stack

| Layer     | Tools |
|-----------|-------|
| Backend   | Python, Flask (blueprints) |
| Database  | MySQL (`mysql-connector-python`) |
| PDF       | PyMuPDF |
| AI        | Groq API (`openai/gpt-oss-20b`), function calling |
| Agents    | LangGraph (workflow), own tool-calling loop, MySQL memory |
| Frontend  | Jinja2 templates, CSS (no framework), vanilla JavaScript |

---

## Project structure

```
ATS_Resume_Analyzer/
├── app.py                    # Flask app, registers blueprints, error pages
├── config.py                 # Settings loaded from .env
├── security.py               # CSRF, rate limiting, session settings, login_required
├── pdf_export.py             # HTML -> PDF (PyMuPDF) for reports and resumes
├── docx_export.py            # Resume -> Word (.docx) with zipfile only
├── navigation.py             # One list of all tools, grouped by the job-search journey
├── database/
│   ├── schema.sql            # Tables + default roles and skills
│   ├── upgrade_v3.sql … v9   # Non-destructive upgrades (only add tables/columns)
│   └── run_sql.py            # Runs a .sql file using the .env settings
├── models/
│   ├── database.py           # MySQL connection
│   └── repository.py         # Owner-checked queries for the newer features
├── resume_parser/
│   ├── pdf_reader.py         # PDF -> text
│   ├── sections.py           # Splits a resume into sections by heading
│   ├── skill_extractor.py    # Skill matching, aliases, evidence
│   ├── job_requirements.py   # Job description -> structured requirements
│   ├── job_matcher.py        # Job Match engine + explainable score
│   ├── scoring_config.py     # Score weights and version (edit to tune)
│   ├── ai_client.py          # Groq client, JSON mode, untrusted-input rules
│   ├── ai_validation.py      # Validation of AI output (quotes, scores, lists)
│   ├── improvement.py        # Resume improvement assistant
│   ├── resume_builder.py     # Optimized resume + templates
│   ├── resume_form.py        # Resume Builder: form data, import, checklist, AI writing help
│   ├── resume_updater.py     # Update Resume with AI + shared honesty checks
│   ├── version_compare.py    # Resume version comparison
│   ├── multi_job.py          # One resume vs several jobs
│   ├── career.py             # Roadmap, project ideas, mock interview
│   ├── ats_score.py          # Rule-based ATS engine for predefined roles
│   ├── general_analyzer.py   # Quality checks, experience level, issues
│   ├── recommendation.py     # Learning resources per skill
│   ├── job_sources.py        # Remotive / Adzuna clients + job_postings cache
│   ├── job_discovery.py      # Posting match ranking + skill demand
│   ├── interview_sim.py      # Interview simulator questions, report, company prep
│   ├── github_portfolio.py   # GitHub REST API client + portfolio analysis
│   ├── ats_lab.py            # File-level ATS compatibility checks
│   └── application_analytics.py  # Tracker statistics
├── routes/                   # one blueprint per feature
├── templates/                # Jinja2 pages, reports/ for PDF layouts
├── tests/                    # pytest suite (fake AI + temporary database)
└── uploads/                  # private resume storage (not served publicly)
```

---

## Setup (Windows)

**Requirements:** Python 3.10+, MySQL 8, a free [Groq API key](https://console.groq.com/keys).

1. **Clone and install**
   ```
   git clone https://github.com/shaileshkasbekar/ATS-Resume-Analyzer.git
   cd ATS-Resume-Analyzer
   python -m venv venv
   venv\Scripts\pip install -r requirements.txt
   ```

2. **Settings** — copy `.env.example` to `.env` and fill in your Groq key, a secret key and your MySQL password.
   ```
   copy .env.example .env
   ```

3. **Database** — creates the database, tables and job roles:
   ```
   venv\Scripts\python.exe database\run_sql.py database\schema.sql
   venv\Scripts\python.exe database\run_sql.py database\upgrade_v3.sql
   venv\Scripts\python.exe database\run_sql.py database\upgrade_v4.sql
   venv\Scripts\python.exe database\run_sql.py database\upgrade_v5.sql
   venv\Scripts\python.exe database\run_sql.py database\upgrade_v6.sql
   venv\Scripts\python.exe database\run_sql.py database\upgrade_v7.sql
   venv\Scripts\python.exe database\run_sql.py database\upgrade_v8.sql
   venv\Scripts\python.exe database\run_sql.py database\upgrade_v9.sql
   ```
   (Online, `database/setup.py` applies any missing upgrade automatically on start.)

4. **Run**
   ```
   venv\Scripts\python.exe app.py
   ```
   Open http://127.0.0.1:5000, register an account and upload a resume (text-based PDF, max 5 MB).

On macOS / Linux use `venv/bin/python` instead of `venv\Scripts\python.exe`.

---

## Accuracy evaluation

```
venv\Scripts\python.exe -m evaluation.evaluate
```

Runs the Job Match engine (rule-based, no AI) on hand-labelled cases in `evaluation/cases.py`
(aliases, look-alike names, "or" choices, preferred markers, listed-only skills) and reports
requirement-extraction precision/recall, matched/missing accuracy and evidence accuracy.
Current result: 100% on all measures for 20 cases / 104 requirements. The set is small and
synthetic: it measures known traps, not accuracy on every real resume.

## Consistent scores (AI answer cache)

The same resume + the same job reuse the AI's earlier answer, so the score does not change
between runs and re-analysis is instant. A changed resume or job is analysed fresh.
"Generate new" features (suggestions, project ideas, interview questions) are never cached.
Answers are stored in `cache/ai/` for 30 days; set `AI_CACHE=0` in `.env` to turn this off.

## Tests

```
venv\Scripts\pip install -r requirements-dev.txt
venv\Scripts\python.exe -m pytest tests
```

AI calls are replaced by fakes, and route tests run on a temporary MySQL database
that is created and deleted automatically (your real data is never touched).

---

## Putting it online

**Live:** <https://ats-resume-analyzer-fn3a.onrender.com>

Hosted for free: the app on **Render** (free web service, `render.yaml`, `gunicorn wsgi:app`) and the
database on **TiDB Cloud Starter** (free, MySQL-compatible, encrypted connection). Every push to `main`
deploys automatically. Steps, free-plan limits and Google Search Console setup: [DEPLOY.md](DEPLOY.md).
To move data between MySQL databases: `python -m tools.migrate_db` (see the file for details).

---

## Adding a job role

Roles live in the database, not in code. Add a row to `job_roles`, its skill groups to `role_skill_groups`
(`common` = required for everyone, `technology` = alternative paths) and its skills to `job_role_skills`
with an importance (`core`, `supporting`, `optional`) and a weight. See `database/upgrade_v3.sql` for examples.
New skills are detected automatically.

---

## Author

**Shailesh Kasbekar** — [GitHub](https://github.com/shaileshkasbekar)
