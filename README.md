# Veritas — AI Research Assistant

**Multi-agent academic research assistant with scholarly source retrieval, strict citation grounding, PDF Q&A, and verified user accounts.**

Enter any academic or research topic, choose a report template (**Research Report**, **Academic Assignment**, **Business Report**, or **Research Paper (Sir's Format)**), and Veritas runs a three-stage multi-agent pipeline (**Planner → Research Writers → Editor**) powered by Google Gemini. It fetches real scholarly papers from **Semantic Scholar** and **arXiv** alongside web sources, enforces a research-only policy before calling any model, verifies citation numbers against retrieved references, checks evidence and originality, and exports polished **Word (`.docx`)** and **PDF** reports — all backed by **PostgreSQL** and email-verified authentication.

---

## Key Capabilities

| Area | What you get |
|---|---|
| **Multi-Agent Pipeline** | Three cooperating agents: **Planner** (outlines sections), **Research Writers** (draft sections in parallel using shared retrieved sources), and **Editor** (reviews, checks quality/length/citations, and repairs cut-off or mismatched sections) |
| **Scholarly Sources** | Fetches real academic papers (authors, year, DOI, abstract) from **Semantic Scholar** and **arXiv**, plus supplementary web lookup via **DuckDuckGo** (`ddgs`), deduplicated and shared across writers |
| **Strict Citation Grounding** | Formats references in **APA**, **MLA**, and **IEEE** styles with no invented metadata; citation numbers in the body are verified against the reference list |
| **Report Templates** | Supports **Research Report**, **Academic Assignment**, **Business Report**, and structured **Research Paper (Sir's Format)** with numbered sections, abstract, keywords, and references |
| **PDF Upload & Q&A** | Upload PDFs (`pypdf`), generate grounded summaries, and ask questions answered strictly from the uploaded document |
| **Evidence & Originality** | **Evidence** tab extracts numeric claims from sources and plots publication-year charts; **Originality** self-check inspects n-gram overlap against retrieved sources |
| **Rewrite & Version History** | Rewrite individual sections on demand and track **version history** in PostgreSQL with diffs and one-click restore |
| **Authentication & Security** | Email-code (OTP) signup, login, **forgot password**, browser-refresh-persistent sessions (`?s=` token), **Argon2** password hashing, **HMAC-SHA256** one-time codes, and per-email rate limiting |
| **Research-Only Policy** | Backend policy gate (`veritas/research.py` + `veritas/policy.py`) filters non-research prompts before model calls and wraps all user input and web results as untrusted data |
| **Quota & Model Fallback** | Automatic fallback across `GEMINI_FALLBACK_MODELS` on rate/daily limits, low-thinking budget for Gemini 3.6/3.8/4, and configurable per-user `DAILY_REPORT_LIMIT` |
| **Exports** | One-click export to formatted **Word (`.docx`)** via `python-docx` and **PDF** via `reportlab` |
| **UI & Localization** | Streamlit workspace with **Dark / Light** theme, **English / Roman Urdu** interface labels, searchable project history, and an **Admin** tab (`ADMIN_EMAILS`) |

---

## System Architecture

```text
Browser (Streamlit UI)                     Backend Services & Agents                 External APIs & Storage
----------------------                     -------------------------                 -----------------------
Login / Signup / Reset ──────────────────► auth.py + security.py (Argon2/HMAC) ────► PostgreSQL (users, sessions,
                                           └─ emailer.py (Console / SMTP OTP)        verification_codes, auth_attempts)

Topic + Template ────────────────────────► research.py (Policy Gate + Rate Limit)
                                           ├─ policy.py (research-only + untrusted wrapper)
                                           ├─ scholar.py + search.py ──────────────► Semantic Scholar / arXiv / DuckDuckGo
                                           ├─ Planner Agent ───────────────────────► Gemini API (with fallback models)
                                           ├─ Research Writers (parallel) ─────────► Gemini API
                                           └─ Editor Agent + citations.py ─────────► PostgreSQL (research_projects,
                                                                                     project_versions)
Report / Agents / Sources /
Evidence / Docs / History ◄─────────────── export.py (.docx / .pdf) + pypdf Q&A
```

---

## Technology Stack

| Layer | Technology |
|---|---|
| **Frontend / UI** | Python · Streamlit (`>=1.40`) · Custom Dark/Light CSS themes |
| **AI & Agents** | Google Gemini (`google-genai >= 1.0`) · Planner / Writer / Editor multi-agent pipeline |
| **Research & Search** | Semantic Scholar API · arXiv API · DuckDuckGo (`ddgs >= 9.0`) |
| **Database** | PostgreSQL (`psycopg[binary] >= 3.2`, parameterized SQL migrations) |
| **Security & Auth** | `argon2-cffi` (password hashing) · HMAC-SHA256 OTPs · SMTP / Console emailer |
| **Document & Export** | `pypdf >= 5.0` (PDF parsing) · `python-docx >= 1.1` (Word) · `reportlab >= 4.2` (PDF) · `pandas >= 2.2` |
| **DevOps & Testing** | Docker & Docker Compose · GitHub Actions CI · `pytest` / `unittest` |

---

## Directory Map

```text
veritas/
├─ app.py                       Streamlit entry point (session restore, login gate, workspace)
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
   ├─ security.py               Argon2 hashing, HMAC-SHA256 OTPs, input validation
   ├─ auth.py                   Signup, OTP verification, login, password reset, rate limiting
   ├─ emailer.py                Email delivery (console dev mode & SMTP)
   ├─ policy.py                 Research-only scope enforcement & untrusted-text wrapping
   ├─ research.py               Backend service orchestrating policy, limits, and pipeline
   ├─ llm.py                    Gemini client wrapper with automatic fallback & quota handling
   ├─ agents.py                 Planner, Research Writer, and Editor agents
   ├─ report.py                 Report assembly, quality verification, and section repair
   ├─ scholar.py                Semantic Scholar & arXiv paper retrieval
   ├─ search.py                 DuckDuckGo web lookup
   ├─ sources.py                Source deduplication and normalization
   ├─ citations.py              APA, MLA, and IEEE citation formatter
   ├─ evidence.py               Numeric claim extraction & publication-year analytics
   ├─ originality.py            N-gram source overlap self-check
   ├─ documents.py              PDF text extraction and grounded Q&A
   ├─ export.py                 Word (.docx) and PDF report generators
   ├─ templates.py              Report & Research Paper section templates
   ├─ i18n.py                   English / Roman Urdu UI labels
   └─ ui/
      ├─ auth_pages.py          Login, signup, OTP verification, and password reset UI
      ├─ styles.py              Dark/Light theme CSS and headers
      └─ workspace.py           Main workspace tabs (Generate, Report, Agents, Sources, Evidence, Docs, History, Admin)
```

---

## Local Setup

### Prerequisites

- **Python 3.10+**
- **PostgreSQL 14+**
- **Google Gemini API Key** (get one from [Google AI Studio](https://aistudio.google.com/))

### Manual Setup

1. **Clone the repository and create a virtual environment:**
   ```bash
   git clone https://github.com/farazdeveloper786/veritas.git
   cd veritas
   python -m venv .venv
   ```
   Activate the environment:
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
   Open `.env` and set at minimum:
   - `DATABASE_URL` — e.g. `postgresql://veritas_user:your-password@localhost:5432/veritas`
   - `GEMINI_API_KEY` — your Gemini API key
   - `OTP_PEPPER` — a long random secret (generate with `python -c "import secrets; print(secrets.token_urlsafe(32))"`)

   > Never commit `.env` to version control.

5. **Run database migrations:**
   ```bash
   python scripts/migrate.py
   ```

6. **Start the application:**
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

1. **Sign up & verify:** Enter your email and password. With `EMAIL_PROVIDER=console` (default for local dev), the 6-digit OTP prints in your terminal; with `EMAIL_PROVIDER=smtp`, it is sent to your inbox.
2. **Generate tab:** Enter an academic/research topic, pick a template and citation style (**APA / MLA / IEEE**), and start generation.
3. **Agents tab:** Inspect how the **Planner**, **Writers**, and **Editor** processed the topic and repaired any weak sections.
4. **Report tab:** Read the compiled report, rewrite individual sections, inspect **version history** (diff & restore), or export to **Word (`.docx`)** / **PDF**.
5. **Sources & Evidence tabs:** Review retrieved Semantic Scholar / arXiv / web references, numeric evidence extracted from sources, publication-year distribution, and originality self-check.
6. **Docs tab:** Upload a PDF to generate a grounded summary and ask document-specific questions.
7. **History tab:** Search and filter past research projects saved in PostgreSQL.

---

## Email Provider Configuration

- `EMAIL_PROVIDER=console` — prints verification and reset codes to the terminal (development only).
- `EMAIL_PROVIDER=smtp` — sends emails via SMTP (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM`). For Gmail, enable 2-Step Verification and use an App Password with `smtp.gmail.com` on port `587`.
- Additional providers (Resend, SendGrid, SES) can be added as branches in `veritas/emailer.py`.

---

## Security & Policy Notes

- **Passwords & OTPs:** Passwords are hashed with **Argon2**; OTPs are hashed with **HMAC-SHA256** using `OTP_PEPPER`, expire after `OTP_TTL_MINUTES`, are single-use, and enforce `OTP_MAX_ATTEMPTS`.
- **No Account Enumeration:** Account rows are created only after OTP verification; existing emails receive identical responses.
- **Rate Limiting:** Login, OTP send, and verification attempts are rate-limited per email in PostgreSQL.
- **Prompt Injection Defense:** All user inputs and external search snippets are wrapped as untrusted data (`veritas/policy.py`), and the research-only policy gate runs in `veritas/research.py` before any LLM call.

---

## Testing

Run the unit test suite (no live database or network required — uses a fake model and mock store):

```bash
python -m unittest tests.test_core
```
or with `pytest`:
```bash
pytest
```

Covers signup/verify/login flows, expired and reused OTPs, rate limiting, research-only policy enforcement, citation formatting, full report pipeline, and Word/PDF export.

---

## Troubleshooting & Limitations

| Topic | Details |
|---|---|
| **Gemini Quotas** | Free-tier rate/daily limits apply. Veritas automatically rotates through `GEMINI_FALLBACK_MODELS` (`gemini-3.6-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, etc.) when a model hits its quota. |
| **Web Search** | Web lookup uses DuckDuckGo (`ddgs`) and may occasionally be rate-limited or blocked on shared IPs. |
| **Session URL Token** | Login sessions persist across browser refreshes via `?s=` in the URL — do not share your active URL. |
| **PDF Q&A** | Uses `pypdf` text extraction; scanned/image-only PDFs without embedded text are not OCR'd. |
| **Originality Check** | Measures n-gram overlap against retrieved sources; it is a self-check helper, not a formal plagiarism or AI detector. |
| **Light Theme & Roman Urdu** | Light theme uses a CSS override; Roman Urdu applies to UI labels while generated reports follow the topic language. |
