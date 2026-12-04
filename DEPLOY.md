# Deploying Veritas

## Option 1: Docker (any machine or VPS)
1. `cp .env.example .env` and set `GEMINI_API_KEY`, `OTP_PEPPER`, `POSTGRES_PASSWORD`,
   `EMAIL_PROVIDER=smtp` plus the SMTP settings, and `ADMIN_EMAILS`.
2. `docker compose up --build -d`
3. Open `http://SERVER_IP:8501`.

## HTTPS (required for real users)
Put a reverse proxy in front. Example with Caddy (automatic certificates), `Caddyfile`:
```
your-domain.com {
    reverse_proxy localhost:8501
}
```
Point the domain's DNS A record at the server, then `caddy run`. Streamlit uses websockets;
Caddy and nginx (with `Upgrade` headers) both support them.

## Option 2: Streamlit Community Cloud
1. Push the project to GitHub (`.env` is in `.gitignore`; never commit it).
2. Create a hosted PostgreSQL database (Neon, Supabase or Railway) and run
   `python scripts/migrate.py` once against it (set `DATABASE_URL` locally for that run).
3. In Streamlit Cloud choose the repo and `app.py`, then add the variables from `.env.example`
   under Settings > Secrets, written as `NAME = "value"` lines.

## Production checklist
- `EMAIL_PROVIDER=smtp` (the console provider prints codes to logs).
- Strong random `OTP_PEPPER`; database not exposed to the internet.
- Back up PostgreSQL regularly.
- Login sessions are kept via a token in the page URL (`?s=...`). Users must not share that URL;
  Logout and password reset revoke it.
