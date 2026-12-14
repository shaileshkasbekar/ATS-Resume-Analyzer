# Putting ATS Resume Analyzer online for free (and on Google)

The app and its MySQL database run on **Railway's Free plan**: $0 per month, no credit card.
Every push to the `main` branch on GitHub redeploys the site automatically. When the app starts,
it creates or upgrades the database tables itself (`python -m database.setup` in the `Procfile`),
then starts the production server (`gunicorn wsgi:app`, settings in `gunicorn.conf.py`).

## What the Free plan gives (checked on railway.com, December 2026)

| | Free plan |
|---|---|
| Price | $0 / month, no credit card, does not expire |
| Usage credit | $5 every month (about 0.5 GB of RAM around the clock) |
| Limits | 1 project with up to 3 services; 0.5 GB RAM per service; 1 volume of 0.5 GB |
| Sleep | A service sleeps after 5 to 10 minutes without traffic and wakes on the next visit (the first page then takes a few seconds) |
| Credit used up | Services **stop** until next month's credit. Nothing is charged. |
| Address | Free `https://…up.railway.app` address with HTTPS |

This project uses 2 services (the app and MySQL). The app runs **1 worker with 4 threads**
(about 125 MB of RAM) so the app and MySQL stay within the monthly credit.
You only pay if you add a card and upgrade yourself (Hobby is $5 / month).

Check your plan and usage: railway.com → your account → **Usage** (and **Plans**).
If the 30-day trial is still running, choose the **Free** plan before it ends: when a trial
ends, running deployments are stopped.

## 1. Railway: app + database (already done for this project)

1. Sign in at <https://railway.com> with GitHub.
2. **New Project → Deploy from GitHub repo →** `ATS-Resume-Analyzer`.
3. In the same project: **+ New → Database → Add MySQL**.
4. Click the app service → **Settings → Networking → Generate Domain**.
   You can edit the first part of the address for free (for example
   `ats-resume-analyzer.up.railway.app`), if that name is free. Do this **before** setting up Google:
   Google treats a new address as a new site.

## 2. App variables

App service → **Variables → Raw Editor**, paste and fill in:

```
MYSQL_URL=${{MySQL.MYSQL_URL}}
SECRET_KEY=paste-a-long-random-text
GROQ_API_KEY=your-groq-key
APP_URL=https://your-address.up.railway.app
SESSION_COOKIE_SECURE=1
BEHIND_PROXY=1
FLASK_DEBUG=0
```

`${{MySQL.MYSQL_URL}}` is typed exactly like that: Railway fills in the database address.
Make a secret key with `python -c "import secrets; print(secrets.token_hex(32))"`.
Never put these values in the code or on GitHub (`.env` is in `.gitignore`).

Railway redeploys. Open the address: you should see the homepage. `/health` shows
`{"status": "ok"}` when the database is connected.

Optional: `WEB_CONCURRENCY` (worker processes, default 1) and `GUNICORN_THREADS` (default 4).
More workers use more RAM and more of the free credit.

## 3. Updating the site

```
git add .
git commit -m "What you changed"
git push
```

Railway rebuilds and switches to the new version only after `/health` answers. If a deploy fails,
the old version keeps running; open the deployment in Railway → **Logs** to see why.

## 4. Google Search

What the app already does: `robots.txt` and `sitemap.xml`, a title, description and canonical
address on the public pages (home, register, log in), structured data, a mobile layout and HTTPS.
Private pages and shared report links send `noindex`, so they never appear in Google.

1. Open <https://search.google.com/search-console> → **Add property → URL prefix** → your address
   (exactly the `APP_URL` value).
2. Choose **HTML tag**. Copy only the `content` value, e.g. `abc123XYZ`.
3. In Railway add the variable `GOOGLE_SITE_VERIFICATION=abc123XYZ`, wait for the redeploy,
   then click **Verify** in Search Console.
4. Search Console → **Sitemaps** → enter `sitemap.xml` → **Submit**.
5. **URL inspection** → paste your address → **Request indexing**.

Google decides if and when a site is shown; nothing guarantees indexing or a ranking.
A new site usually appears for its exact name within days to a few weeks. Broad searches such as
"ATS resume checker" are competitive and take much longer. Links to the site from your GitHub
profile, LinkedIn and portfolio help Google find it.

## Things to know

- **Uploaded files on the free plan:** the app's disk is wiped on every redeploy, restart or sleep
  (the free plan's one volume is used by MySQL). Resume **text**, analyses, drafts and versions are
  stored in MySQL and are kept. When an original file is gone, "Download" rebuilds a clean PDF from
  the saved text instead.
- **Database size:** the MySQL volume holds 0.5 GB on the free plan.
- **Separate settings instead of MYSQL_URL:** `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`,
  `MYSQL_PASSWORD`, `MYSQL_DATABASE` also work.
- **Email reminders:** add the `SMTP_*` variables (see `tools/reminders.py`) and run
  `python -m tools.reminders` weekly as a Railway cron job (a cron job counts as a service).
- **Admin page:** optional, set `ADMIN_EMAILS` to your login email.
- **Rate limits** are kept in memory in the app process.
- **Career platform modules (optional variables):** `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` add Adzuna
  (India) jobs to Job Discovery; without them only Remotive is used. `GITHUB_TOKEN` (a token with no
  scopes) raises the GitHub limit from 60 to 5000 requests per hour. `LOG_LEVEL` sets log detail.
- **OCR** for scanned PDFs needs Tesseract on the server; without it the app asks for a text-based file.
- **Other free hosts** were checked in December 2026: Render's free web service has no MySQL (its free
  Postgres expires after 30 days) and wipes files the same way; Aiven no longer offers free MySQL;
  Koyeb has no free web service. Moving would need a database migration with no benefit.
