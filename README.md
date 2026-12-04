# Veritas — AI Research Assistant

**Multi-agent academic research assistant with scholarly paper retrieval, deterministic citation grounding, PDF Q&A, and verified user accounts.**

Enter any academic or research topic, choose a report template (**Research Report**, **Academic Assignment**, **Business Report**, or **Research Paper (Sir's Format)**), and Veritas runs a backend-enforced research-only policy gate followed by a three-stage multi-agent pipeline (**Planner → Parallel Research Writers → Editor**) powered by Google Gemini. It retrieves real academic papers from **Semantic Scholar** and **arXiv** alongside **DuckDuckGo** web sources, remaps per-section citations into a single deduplicated **APA / MLA / IEEE** reference list, scores report quality (completion, sourcing, citation density, and Flesch readability), runs numeric evidence and 8-gram originality self-checks, and exports formatted **Word (`.docx`)** and **PDF** documents — all backed by **PostgreSQL** and Argon2/OTP authentication.

---

## Key Capabilities

| Area | What you get |
|---|---|
| **Research-Only Policy Gate** | Enforced in the backend service layer (`veritas/research.py` + `veritas/policy.py`) before any model call: validates length (`8–300` chars), blocks prompt-injection and off-topic/non-academic patterns, and routes ambiguous topics to a fail-closed Gemini classifier (`temperature=0`, JSON mode) |
| **Prompt Injection Defense** | All user inputs and external web/paper snippets are stripped of control characters and wrapped in `<<<LABEL ... >>>` untrusted-data delimiters |
| **Multi-Agent Pipeline** | **Planner Agent** outlines sections → **Parallel Research Writers** (`ThreadPoolExecutor`) draft sections concurrently from a shared source pool → **Editor Agent** reviews, repairs cut-off/weak sections, and compiles the final report |
| **Scholarly & Web Retrieval** | Fetches real paper metadata (title, authors, year, venue, DOI, abstract) from **Semantic Scholar** and **arXiv** (`veritas/scholar.py`), supplemented by **DuckDuckGo** (`ddgs`) web lookup and deduplicated via `veritas/sources.py` |
| **Deterministic Citations** | Formats **APA**, **MLA**, and **IEEE** bibliographies strictly from retrieved metadata (`veritas/citations.py`) — missing authors/years are never hallucinated. Per-section `[1..k]` citations are remapped to global reference numbers (`remap_citations`) |
| **Quality Scoring (0–100)** | Automatically scores every report (`compute_quality`): **40 pts** section completion, **30 pts** sourced sections, **20 pts** in-text year citations per 1,000 words, and **10 pts** **Flesch Reading Ease** (`Easy to read` / `Moderate` / `Dense / academic`) |
| **Report Templates** | **Research Report**, **Academic Assignment**, **Business Report**, and structured **Research Paper (Sir's Format)** (Title, Author, Affiliation, Abstract, Keywords, Sections 1–7, `8. References`) |
| **Evidence & Originality** | **Evidence** tab extracts numeric statements (`%`, `million`, `billion`, etc.) from retrieved snippets and plots publication-year counts; **Originality** tab runs a local 8-word shingle overlap check (`≥50%` match flagged) and 6-gram repetition check |
| **PDF Upload & Q&A** | Upload PDFs (`pypdf`), generate grounded summaries, and ask questions answered strictly from the extracted document text (`veritas/documents.py`) |
| **Rewrite & Version History** | Rewrite any individual section with fresh research (`regenerate_section`) and store snapshots in `project_versions` with diffs and one-click restore |
| **Adaptive Gemini Client** | Shared thread-safe `RateLimiter` across parallel writers (backs off `×1.5` up to 20s on `429`/`RESOURCE_EXHAUSTED`, recovers `×0.9` on success), per-model cooldowns, automatic fallback across `GEMINI_FALLBACK_MODELS`, and `thinking_level="low"` for Gemini 3.6/3.8/4 |
| **Auth & Security** | Email-OTP signup, login, **forgot password**, browser-refresh-persistent sessions (`?s=` token), **Argon2** password hashing, **HMAC-SHA256** single-use OTPs (`OTP_PEPPER`), no account enumeration, and per-email rate limiting |
| **Database** | PostgreSQL with 7 tables (`users`, `verification_codes`, `auth_attempts`, `research_projects`, `password_resets`, `sessions`, `project_versions`) via parameterized queries only |
| **Exports & UI** | One-click **Word (`.docx`)** and **PDF** export, **Dark / Light** theme, **English / Roman Urdu** UI labels, searchable history, and **Admin** tab (`ADMIN_EMAILS`, `DAILY_REPORT_LIMIT`) |

---

## System Architecture

```text
Browser (Streamlit UI)                     Backend Services & Agents                 External APIs & PostgreSQL
----------------------                     -------------------------                 --------------------------
Login / Signup / Reset ──────────────────► auth.py + security.py (Argon2/HMAC) ────► PostgreSQL: users, sessions,
                                           └─ emailer.py (Console / SMTP OTP)        verification_codes, auth_attempts,
                                                                                     password_resets

Topic + Template + Style ────────────────► research.py (Policy + Daily Limit)
                                           ├─ policy.py (regex + LLM classifier)
                                           ├─ scholar.py + search.py ──────────────► Semantic Scholar / arXiv / DuckDuckGo
                                           ├─ Planner Agent ───────────────────────► Gemini API (RateLimiter + Fallbacks)
                                           ├─ Research Writers (ThreadPool) ───────► Gemini API
                                           └─ Editor + remap_citations + Quality ──► PostgreSQL: research_projects,
                                                                                     project_versions
Report / Agents / Sources /
Evidence / Docs / History ◄─────────────── export.py (.docx / .pdf) + pypdf Q&A
```

---

## Technology Stack

| Layer | Technology |
|---|---|
| **Frontend / UI** | Python 3.10+ · Streamlit (`>=1.40`) · Custom Dark/Light CSS themes (`veritas/ui/styles.py`) |
| **AI & Agents** | Google Gemini (`google-genai >= 1.0`) · Planner / Parallel Writers / Editor multi-agent pipeline |
| **Research & Search** | Semantic Scholar Graph API · arXiv Atom API · DuckDuckGo (`ddgs >= 9.0`) |
| **Database** | PostgreSQL 14+ · `psycopg[binary] >= 3.2` (parameterized SQL queries & migrations) |
| **Security & Auth** | `argon2-cffi >= 23.1` · HMAC-SHA256 OTPs · `smtplib` / console emailer |
| **Documents & Export** | `pypdf >= 5.0` · `python-docx >= 1.1` · `reportlab >= 4.2` · `pandas >= 2.2` |
| **DevOps & Testing** | Docker & Docker Compose · GitHub Actions CI · `pytest >= 8.0` / `unittest` |

---

## Directory Map

```text
veritas/
├─ app.py                       Streamlit entry point (session restore via ?s=, login gate, workspace)
├─ requirements.txt             Python dependencies
├─ .env.example                 Environment variable template
├─ Dockerfile                   Container image definition
├─ docker-compose.yml           App + PostgreSQL multi-container setup
├─ DEPLOY.md                    Production deployment and HTTPS reverse-proxy guide
├─ Veritas_Run_Commands.pdf     Quick reference run commands
├─ .github/workflows/tests.yml  GitHub Actions CI workflow
├─ .streamlit/config.toml       Streamlit server & theme configuration
├─ migrations/
│  ├─ 001_init.sql              Core tables: users, verification_codes, auth_attempts, research_projects
│  └─ 002_features.sql          Extended tables: password_resets, sessions, project_versions
├─ scripts/
│  └─ migrate.py                Applies SQL migrations to PostgreSQL
├─ tests/
│  └─ test_core.py              Unit tests (auth, OTPs, rate limits, policy, citations, pipeline, exports)
└─ veritas/
   ├─ __init__.py               App metadata (APP_NAME, TAGLINE)
   ├─ config.py                 Environment configuration loader
   ├─ db.py                     PostgreSQL repository (parameterized queries only)
   ├─ security.py               Argon2 password hashing, HMAC-SHA256 OTPs, input validation
   ├─ auth.py                   Signup, OTP verification, login, password reset, session & rate limits
   ├─ emailer.py                Email delivery (console dev mode & SMTP)
   ├─ policy.py                 Research-only scope rules & <<<LABEL>>> untrusted-text wrapping
   ├─ research.py               Backend service layer enforcing policy & daily limits before LLM calls
   ├─ llm.py                    Gemini wrapper (RateLimiter, retries, model cooldowns, fallback chain)
   ├─ agents.py                 Planner, Research Writer, Editor, and topic-classifier agents
   ├─ report.py                 Pipeline orchestration, citation remapping, Flesch & quality scoring
   ├─ scholar.py                Semantic Scholar & arXiv paper retrieval and XML/JSON parsers
   ├─ search.py                 DuckDuckGo web lookup
   ├─ sources.py                Source normalization and DOI/URL deduplication
   ├─ citations.py              Deterministic APA, MLA, and IEEE bibliography formatter
   ├─ evidence.py               Numeric fact extraction & publication-year counts from sources
   ├─ originality.py            Local 8-word shingle overlap & 6-gram repetition self-check
   ├─ documents.py              PDF text extraction (`pypdf`) and grounded document Q&A
   ├─ export.py                 Word (.docx) and PDF report generators
   ├─ templates.py              Report & Research Paper section templates
   ├─ i18n.py                   English / Roman Urdu UI label translations
   └─ ui/
      ├─ auth_pages.py          Login, signup, OTP verification, and forgot-password pages
      ├─ styles.py              Dark/Light theme CSS and headers
      └─ workspace.py           Workspace tabs (Generate, Report, Agents, Sources, Evidence, Docs, History, Admin)
```

---

## Local Setup

### Prerequisites

- **Python 3.10 or newer**
- **PostgreSQL 14 or newer**
- **Google Gemini API Key** ([Google AI Studio](https://aistudio.google.com/))

### Manual Setup

1. **Clone the repository and create a virtual environment:**
   ```bash
   git clone https://github.com/farazdeveloper786/veritas.git
   cd veritas
   python -m venv .venv
   ```
   Activate the virtual environment:
   - Windows (PowerShell): `.venv\Scripts\Activate.ps1`
   - Linux / macOS: `source .venv/bin/activate`

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Create the PostgreSQL database and user:**
   ```sql
   CREATE USER veritas_user WITH PASSWORD 'choose-a-strong-password';
   CREATE DATABASE veritas OWNER veritas_user;
   ```

4. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   Update `.env` with your values:
   - `DATABASE_URL` — e.g. `postgresql://veritas_user:your-password@localhost:5432/veritas`
   - `GEMINI_API_KEY` — your Gemini API key
   - `OTP_PEPPER` — long random secret (`python -c "import secrets; print(secrets.token_urlsafe(32))"`)
   - Optional: `GEMINI_MODEL` (default `gemini-3.6-flash`), `GEMINI_FALLBACK_MODELS`, `DAILY_REPORT_LIMIT` (default `10`), `ADMIN_EMAILS`

   > Never commit `.env` to version control.

5. **Apply database migrations:**
   ```bash
   python scripts/migrate.py
   ```

6. **Run the app:**
   ```bash
   streamlit run app.py
   ```

### Docker Setup

```bash
cp .env.example .env
# Fill in GEMINI_API_KEY, OTP_PEPPER, and POSTGRES_PASSWORD in .env
docker compose up --build
```
See [DEPLOY.md](DEPLOY.md) for HTTPS reverse-proxy setup and production hosting notes.

---

## How to Use

1. **Sign up & verify:** Create an account with your email and password. With `EMAIL_PROVIDER=console` (default for local dev), the 6-digit OTP prints in your terminal; with `EMAIL_PROVIDER=smtp`, it is delivered via SMTP.
2. **Generate tab:** Enter a research topic (8–300 characters), choose a template and citation style (**APA / MLA / IEEE**), and run the multi-agent pipeline.
3. **Agents tab:** Inspect per-agent runtime, request/retry counts, fallback mode, word count, and source count for Planner, each Research Writer, and Editor.
4. **Report tab:** Read the generated report, inspect its 0–100 Quality Score, rewrite individual sections, browse **version history** (diff & restore), or export to **Word (`.docx`)** / **PDF**.
5. **Sources & Evidence tabs:** Inspect retrieved Semantic Scholar / arXiv / web references, extracted numeric facts, publication-year chart, and the 8-gram originality self-check.
6. **Docs tab:** Upload a PDF for grounded summarization and document-only Q&A.
7. **History tab:** Search and filter saved projects stored in PostgreSQL.

---

## Email Provider Configuration

- `EMAIL_PROVIDER=console` — prints verification and password-reset codes to the terminal (development only).
- `EMAIL_PROVIDER=smtp` — sends emails via SMTP (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM`). For Gmail, enable 2-Step Verification and use an App Password with `smtp.gmail.com` on port `587`.
- Additional providers (Resend, SendGrid, SES) can be added as branches in `veritas/emailer.py`.

---

## Security & Policy Notes

- **Passwords & OTPs:** Passwords use **Argon2** (`argon2-cffi`); OTPs are hashed with **HMAC-SHA256** (`OTP_PEPPER`), expire after `OTP_TTL_MINUTES` (default 10), are single-use, and enforce `OTP_MAX_ATTEMPTS` (default 5).
- **No Account Enumeration:** User rows are inserted into `users` only after OTP verification; existing emails receive identical responses.
- **Rate Limiting:** Login, OTP send, and verification attempts are rate-limited per email in `auth_attempts` (`LOGIN_MAX_ATTEMPTS`, `LOGIN_LOCK_MINUTES`).
- **Backend Policy Enforcement:** `veritas/research.py` enforces the research-only policy gate before any LLM call, failing closed if the scope classifier is unreachable.

---

## Testing

Run the unit test suite (no live database or network required — uses a fake LLM and mock store):

```bash
python -m unittest tests.test_core
```
or with `pytest`:
```bash
pytest
```

Covers signup/verify/login flows, expired and reused OTPs, rate limiting, research-only policy enforcement, deterministic citation formatting, full report pipeline, and Word/PDF export.

---

## Troubleshooting & Limitations

| Topic | Details |
|---|---|
| **Gemini Quotas** | Free-tier rate/daily limits apply. Veritas automatically cools down throttled models and rotates through `GEMINI_FALLBACK_MODELS` (`gemini-3.6-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, etc.). |
| **Web Search** | Web lookup uses DuckDuckGo (`ddgs`) and may occasionally be rate-limited on shared IPs. |
| **Session URL Token** | Login sessions survive browser refreshes via `?s=` in the URL — do not share your active URL. |
| **PDF Q&A** | Uses `pypdf` text extraction; scanned/image-only PDFs without embedded text are not OCR'd. |
| **Originality Check** | Measures 8-word shingle overlap against retrieved source snippets; it is a self-check prompt to paraphrase and cite, not a formal plagiarism or AI detector. |
| **Light Theme & Roman Urdu** | Light theme uses a CSS override; Roman Urdu applies to UI labels while generated reports follow the topic language. |
