# Veritas - AI Research Assistant

Streamlit + Python app with email-verified accounts, PostgreSQL storage and a research-only
multi-agent report pipeline (Planner, Research Writers, Editor) using Gemini.

## Structure
```
app.py                  entry point (login gate -> workspace)
veritas/
  config.py             environment settings
  db.py                 PostgreSQL repository (parameterized queries only)
  security.py           Argon2 password hashing, HMAC one-time codes, validation
  auth.py               signup + email-code verification, login, rate limits
  emailer.py            email providers: console (dev) / smtp
  policy.py             research-only policy + untrusted-text wrapping
  research.py           service layer (policy enforced here, in the backend)
  agents.py, report.py  Planner / Writers / Editor pipeline, quality check
  citations.py          APA / MLA / IEEE formatting (no invented metadata)
  export.py             Word / PDF export
  ui/                   Streamlit pages
migrations/001_init.sql users, verification_codes, auth_attempts, research_projects
scripts/migrate.py      applies migrations
tests/test_core.py      unit tests (no DB or network needed)
Dockerfile, docker-compose.yml, DEPLOY.md, .github/workflows/tests.yml
```

## Features
- Email-code signup, login, **forgot password**, **sessions that survive a browser refresh**
- **Admin tab** (set `ADMIN_EMAILS`), **daily report limit** per user (`DAILY_REPORT_LIMIT`)
- Real papers (authors, year, DOI) from Semantic Scholar and arXiv; citation numbers match the reference list
- **PDF upload**: summary and Q&A answered only from the document
- Evidence tab (numbers found in sources, publication-year chart), originality self-check
- Rewrite one section, **version history** with diff and restore
- Light/Dark theme, English / Roman Urdu interface labels, history search and filters
- Docker, GitHub Actions tests, deployment guide (`DEPLOY.md`)

## Setup
1. Python 3.10+: `python -m venv .venv`, activate it, then `pip install -r requirements.txt`
2. PostgreSQL: create a database and user
   ```sql
   CREATE USER veritas_user WITH PASSWORD 'choose-a-strong-password';
   CREATE DATABASE veritas OWNER veritas_user;
   ```
3. `cp .env.example .env` and fill in `DATABASE_URL`, `GEMINI_API_KEY`, `OTP_PEPPER`.
   Never commit `.env`.
4. `python scripts/migrate.py`
5. `streamlit run app.py`

## Email provider
- `EMAIL_PROVIDER=console`: prints the code in the terminal. Development only.
- `EMAIL_PROVIDER=smtp`: set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM`.
  For Gmail use an App Password (needs 2-step verification), host `smtp.gmail.com`, port 587.
- Receiving the code proves the user can read that mailbox. It does not prove the address
  belongs to Gmail or any other specific provider.
- To add another provider (Resend, SendGrid, SES), add a branch in `veritas/emailer.py`.

## Security notes
- Passwords: Argon2. Codes: HMAC-SHA256 with `OTP_PEPPER`, single use, expire, max attempts.
- Login/code/send attempts are rate limited per email in PostgreSQL.
- Account is created only after the code is verified. Existing emails get the same response
  (no account enumeration).
- Research-only policy runs in `veritas/research.py`, before any model call. It is a keyword
  and pattern check, so it can be wrong; users are told to rephrase. User input and web results
  are wrapped as untrusted data in prompts. This is a product-scope rule, not legal compliance.

## Docker
`docker compose up --build` (see `DEPLOY.md` for HTTPS and hosting).

## Limitations
- Needs a Gemini API key; free-tier quotas apply. Web search uses DuckDuckGo and may be blocked.
- The login token is kept in the page URL (`?s=`) so refresh keeps you signed in; do not share that URL.
  Rate limits are per email, not per IP (Streamlit does not expose client IPs reliably).
- The Light theme is a CSS override and may miss some widgets. Roman Urdu applies to interface labels only.
- The originality check is NOT a plagiarism or AI detector. PDF Q&A does not read scanned PDFs (no OCR).
- Sources come from search snippets. Authors and years are not guessed; verify every reference.
- Charts are limited to what retrieved data supports (source years, numeric statements); no diagrams.
- Use HTTPS (reverse proxy) in production.

## Tests
`python -m unittest tests.test_core` (or `pytest`). Covers signup/verify/login, expired and reused
codes, rate limits, policy, citations, report pipeline with a fake model, Word/PDF export.

## Speed and reliability (writers failing or slow?)
- Search runs once per report and is shared by all writers (not once per writer).
- Thinking is set to "low" for Gemini 3.6/3.8/4, so thinking tokens do not use up the output budget.
- If a model hits its rate or daily limit, the app switches to a backup model from
  `GEMINI_FALLBACK_MODELS` automatically. Each model has its own quota.
- Each section is checked (length, cut-off text, bad citation numbers) and repaired once if needed.
- Models: `gemini-3.6-flash` (default), `gemini-3.5-flash-lite` (fastest), `gemini-3.8-flash`,
  `gemini-4-argon`, `gemini-3.1-flash-lite`. See your limits at https://aistudio.google.com/rate-limit
