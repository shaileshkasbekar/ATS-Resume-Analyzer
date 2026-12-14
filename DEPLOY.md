# Putting ATS Resume Analyzer online for free (and on Google)

Two free services, no credit card:

| Part | Service | Free plan (checked December 2026) |
|---|---|---|
| Website (Flask app) | **Render** free web service | 512 MB RAM, HTTPS address `https://<name>.onrender.com`, deploys every push to `main` |
| Database | **TiDB Cloud Starter** (MySQL-compatible) | 25 GiB storage and 250 million "request units" per month, no card |

Render has no free MySQL, so the database lives at TiDB Cloud. The app connects to it over an
encrypted (TLS) connection; this switches on automatically for `*.tidbcloud.com` addresses.

When the app starts it creates or upgrades the tables itself (`python -m database.setup`), then
starts the production server (`gunicorn wsgi:app`, settings in `gunicorn.conf.py`: 1 worker, 4 threads).
All Render settings are in `render.yaml`.

## Limits of the free plans

- **Render sleeps** after 15 minutes without visitors. The next visit wakes it, which takes **about one minute**.
- Render gives **750 free hours** per month (enough for one service all month), **5 GB** of traffic per month.
  If the traffic runs out, Render pauses the site until next month; nothing is charged without a card.
- **Files on Render are wiped** on every deploy, restart and sleep. Resume text, analyses, drafts and versions
  are in the database and are kept. When an original file is gone, "Download" rebuilds a clean PDF from the saved text.
- **TiDB:** if the monthly free quota is used up, the database is slowed down until next month (not charged).
- Do not add a credit card to either service unless you choose to pay.

## 1. Database: TiDB Cloud

1. Sign up at <https://tidbcloud.com> (Google or GitHub login).
2. Create a **Starter** (free) cluster. Region: **AWS Singapore (ap-southeast-1)**, close to Render's Singapore region.
3. Open the cluster → **Connect**. Choose **Connect with: General** (or Python), and click **Generate password**.
   Copy the host, port (4000), user (looks like `xxxxxxxx.root`) and the password.
4. Your database address is:

   ```
   mysql://USER:PASSWORD@HOST:4000/ats_resume_analyzer
   ```

   If the password has symbols such as `@`, `:` or `/`, generate a new one without them (or URL-encode them).

## 2. Copy the existing data (from the old Railway MySQL)

In your local `.env` (never commit it), add:

```
SOURCE_MYSQL_URL=mysql://...        # the old database (Railway: MySQL service → Variables → MYSQL_PUBLIC_URL)
TARGET_MYSQL_URL=mysql://...        # the TiDB address from step 1
```

Then:

```
venv\Scripts\python.exe -m tools.migrate_db           # shows what will be copied, changes nothing
venv\Scripts\python.exe -m tools.migrate_db --copy    # creates the tables in TiDB and copies every row
```

It ends with "every row count matches". It refuses to overwrite a target that already has users.

## 3. Website: Render

1. Sign up at <https://render.com> with **GitHub**.
2. **New → Blueprint** → choose the `ATS-Resume-Analyzer` repository. Render reads `render.yaml`.
3. Fill in the two values it asks for:
   - `MYSQL_URL`: the TiDB address from step 1
   - `GROQ_API_KEY`: your Groq key (from your local `.env`)
4. **Apply**. The first build takes a few minutes. Your address is shown at the top, like
   `https://ats-resume-analyzer.onrender.com`. `/health` shows `{"status": "ok"}` when the database is connected.

Optional variables (Render → the service → **Environment**): `APP_URL` (only if you use another address),
`ADMIN_EMAILS`, `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `GITHUB_TOKEN`, `GOOGLE_SITE_VERIFICATION`.

## 4. Updating the site

```
git add .
git commit -m "What you changed"
git push
```

Render builds the new version and switches to it only when `/health` answers. If a build fails,
the old version keeps running: Render → the service → **Events / Logs** shows why.

## 5. Google Search

Already done by the app: `robots.txt`, `sitemap.xml`, titles, descriptions and canonical addresses on the
public pages (home, register, log in), structured data, a mobile layout and HTTPS. Private pages, shared
report links and error pages send `noindex`, so they never appear in Google.

1. <https://search.google.com/search-console> → **Add property → URL prefix** → your Render address.
2. Choose **HTML tag**; copy only the `content` value.
3. Render → the service → **Environment** → add `GOOGLE_SITE_VERIFICATION` with that value. After the
   redeploy, click **Verify**.
4. **Sitemaps** → `sitemap.xml` → **Submit**.
5. **URL inspection** → your address → **Request indexing**.

Google decides if and when a site is shown; nothing guarantees indexing or a ranking. A new site usually
appears for its exact name within days to a few weeks; broad searches such as "ATS resume checker" take
much longer. Links from your GitHub profile, LinkedIn and portfolio help Google find it.

## Things to know

- **Separate settings instead of MYSQL_URL:** `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`,
  `MYSQL_DATABASE` (and `MYSQL_SSL=1` for an encrypted connection) also work.
- **Email reminders:** Render's free plan blocks the email ports (25, 465, 587), so `tools/reminders.py`
  cannot send email from Render for free.
- **Admin page:** set `ADMIN_EMAILS` to your login email.
- **Rate limits** are kept in memory in the app process.
- **Career modules:** `ADZUNA_APP_ID` / `ADZUNA_APP_KEY` add Adzuna (India) jobs; `GITHUB_TOKEN` (no scopes)
  raises the GitHub limit from 60 to 5000 requests per hour.
- **OCR** for scanned PDFs needs Tesseract on the server; without it the app asks for a text-based file.
- **Railway** (the previous host) is no longer needed. Its files (`Procfile`, `railway.json`) are kept and
  still work if you ever go back.
