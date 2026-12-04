"""All settings come from environment variables (see .env.example). No secrets in code."""
import os

try:
    from pathlib import Path
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=True)
except ImportError:  # python-dotenv is optional at import time
    pass


def _int(name, default):
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


class Settings:
    @property
    def database_url(self):
        return os.getenv("DATABASE_URL", "")

    @property
    def gemini_key(self):
        return os.getenv("GEMINI_API_KEY", "")

    @property
    def default_model(self):
        return os.getenv("GEMINI_MODEL", "gemini-3.6-flash")

    @property
    def fallback_models(self):
        raw = os.getenv("GEMINI_FALLBACK_MODELS", "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.6-flash")
        return [m.strip() for m in raw.split(",") if m.strip()]

    @property
    def email_provider(self):
        return os.getenv("EMAIL_PROVIDER", "console").lower()

    @property
    def otp_pepper(self):
        return os.getenv("OTP_PEPPER", "")

    @property
    def admin_emails(self):
        return {e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()}

    daily_report_limit = property(lambda s: _int("DAILY_REPORT_LIMIT", 10))
    session_days = property(lambda s: _int("SESSION_DAYS", 7))
    otp_ttl_minutes = property(lambda s: _int("OTP_TTL_MINUTES", 10))
    otp_max_attempts = property(lambda s: _int("OTP_MAX_ATTEMPTS", 5))
    login_max_attempts = property(lambda s: _int("LOGIN_MAX_ATTEMPTS", 5))
    login_lock_minutes = property(lambda s: _int("LOGIN_LOCK_MINUTES", 15))
    send_max_per_window = property(lambda s: _int("OTP_SEND_MAX", 3))
    send_window_minutes = property(lambda s: _int("OTP_SEND_WINDOW_MINUTES", 15))


settings = Settings()
