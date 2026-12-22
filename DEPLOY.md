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
  Section 7 keeps it awake for free.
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

## 4. Email for "Forgot password" (free, optional)

Render's free plan blocks the normal email ports, so the app sends email through **Brevo's HTTPS API**.
Until this is set up, the "Forgot password?" page says that reset by email is not available yet.

1. Sign up at <https://www.brevo.com> (free plan). Check the free daily email limit on their pricing page.
   Brevo asks you to **verify a phone number** before the first email is sent. For the organisation address
   (shown in emails) a college or work address is fine; it does not need to be your home address.
2. **Settings → Senders, domains, IPs → Senders → Add a sender**: the address the reset emails come from
   (a Gmail address works; choose **Add this sender anyway** at the "free email address" warning). Brevo emails
   a 6-digit code to that address; enter it to verify. Use an address you can open.
3. **Settings → SMTP & API → API keys & MCP → Generate API key**: name `render`, expiry *No expiration*,
   access **Restricted**, and set only **Transactional email = All** (everything else *None*). Copy the key
   (it is shown once). Do **not** click "Activate for API keys" (IP blocking): Render's free plan has no fixed
   IP address, so it would block the website.
4. Render → the service → **Environment** → add:
   - `BREVO_API_KEY`: the key
   - `MAIL_FROM_EMAIL`: the verified sender address
   - `MAIL_FROM_NAME` (optional): `ATS Resume Analyzer`
5. Save and deploy, then try **Log in → Forgot password?** with your own email.

Emails sent from a Gmail address through another service can land in **Spam**; the page tells users to look there
(in the first real test the email arrived in the inbox).
Brevo switches off a key after **90 days without use**: if reset emails stop working after a quiet period,
generate a new key the same way and replace `BREVO_API_KEY` in Render.
For local testing you can use SMTP instead (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, see `tools/reminders.py`).

Reset links work once, expire after 30 minutes, and only a hash of each link is stored (`password_resets`, `database/upgrade_v10.sql`).

## 5. Updating the site

```
git add .
git commit -m "What you changed"
git push
```

Render builds the new version and switches to it only when `/health` answers. If a build fails,
the old version keeps running: Render → the service → **Events / Logs** shows why.

## 6. Google Search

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

## 7. Keep the site awake (free)

1. Sign up at <https://cron-job.org> (free, no card).
2. **Create cronjob**: URL `https://ats-resume-analyzer-fn3a.onrender.com/health`, schedule **every 10 minutes**
   (safely under Render's 15-minute sleep timer; every minute only adds requests for no benefit).
3. **Notifications**: turn on "notify me when the job fails", so you get an email if the site is really down.

`/health` also checks the database, so a failure means a real problem. One always-on service fits in Render's
750 free hours per month.

If cron-job.org shows **Failed (output too large)**, open the job's **EDIT → ADVANCED** tab and set the
request method to **HEAD**: it then receives only the status code, never a page. If the job ever shows
**Inactive**, cron-job.org switched it off after repeated failures: tick it and choose **Enable**.

The repository also has a GitHub Actions job (`.github/workflows/keep-awake.yml`) that checks `/health`, but
it only runs when started by hand (**Actions → Check the live site → Run workflow**). It no longer runs on a
schedule: GitHub ran it hours late, and it failed for days while the site answered normally elsewhere, which only
sent failure emails.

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
