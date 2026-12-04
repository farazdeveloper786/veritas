"""Signup with email-code verification, login and rate limits.

The account row is created only after the emailed code is verified. Codes are
single-use, expire, and are limited in attempts. Passwords are hashed.
The store is injected so the logic can be unit-tested without a database.
"""
from dataclasses import dataclass
import hashlib
import secrets
from datetime import timedelta

from . import emailer, security
from .config import settings
from .db import utcnow

GENERIC_SENT = "If this address can be registered, a verification code has been sent."
BAD_CODE = "That code is invalid or has expired. Request a new code."


@dataclass
class Result:
    ok: bool
    message: str
    user: dict | None = None


def start_signup(store, email, password, now=None):
    now = now or utcnow()
    email = security.normalize_email(email)
    if not security.valid_email(email):
        return Result(False, "Please enter a valid email address.")
    problem = security.password_problem(password)
    if problem:
        return Result(False, problem)

    sent = store.count_attempts(email, "send", settings.send_window_minutes, False)
    if sent >= settings.send_max_per_window:
        return Result(False, "Too many codes requested. Please wait a few minutes.")
    store.record_attempt(email, "send", True)

    if store.get_user_by_email(email):
        return Result(True, GENERIC_SENT)  # do not reveal that the account exists

    code = security.new_code()
    store.invalidate_pending(email)
    store.create_pending(email, security.hash_code(email, code),
                         security.hash_password(password),
                         now + timedelta(minutes=settings.otp_ttl_minutes))
    try:
        emailer.send_code(email, code, settings.otp_ttl_minutes)
    except emailer.EmailError as e:
        store.invalidate_pending(email)
        return Result(False, str(e))
    return Result(True, GENERIC_SENT)


def verify_signup(store, email, code, now=None):
    now = now or utcnow()
    email = security.normalize_email(email)
    code = (code or "").strip()
    if not (code.isdigit() and len(code) == 6):
        return Result(False, "Enter the 6-digit code.")

    pending = store.latest_pending(email)
    if not pending or pending["expires_at"] <= now:
        return Result(False, BAD_CODE)
    if pending["attempts"] >= settings.otp_max_attempts:
        store.mark_pending_used(pending["id"])
        return Result(False, "Too many wrong attempts. Request a new code.")

    if not security.check_code(email, code, pending["code_hash"]):
        store.bump_pending_attempts(pending["id"])
        store.record_attempt(email, "otp", False)
        return Result(False, BAD_CODE)

    store.mark_pending_used(pending["id"])  # single use
    user_id = store.create_user(email, pending["password_hash"])
    if user_id is None:
        return Result(False, BAD_CODE)
    return Result(True, "Email verified. Your account is active.",
                  {"id": user_id, "email": email})


def login(store, email, password):
    email = security.normalize_email(email)
    fails = store.count_attempts(email, "login", settings.login_lock_minutes, True)
    if fails >= settings.login_max_attempts:
        return Result(False, "Too many failed attempts. Try again later.")

    user = store.get_user_by_email(email) if security.valid_email(email) else None
    if user is None:
        security.verify_password(password or "", security.hash_password("dummy-password-1"))
        ok = False
    else:
        ok = security.verify_password(password or "", user["password_hash"])
    store.record_attempt(email, "login", ok)
    if not ok:
        return Result(False, "Incorrect email or password.")
    store.touch_login(user["id"])
    return Result(True, "Logged in.", {"id": user["id"], "email": user["email"]})


# ---------- password reset ----------
def start_reset(store, email, now=None):
    now = now or utcnow()
    email = security.normalize_email(email)
    if not security.valid_email(email):
        return Result(False, "Please enter a valid email address.")
    sent = store.count_attempts(email, "reset_send", settings.send_window_minutes, False)
    if sent >= settings.send_max_per_window:
        return Result(False, "Too many codes requested. Please wait a few minutes.")
    store.record_attempt(email, "reset_send", True)
    if store.get_user_by_email(email):
        code = security.new_code()
        store.invalidate_resets(email)
        store.create_reset(email, security.hash_code(email, code),
                           now + timedelta(minutes=settings.otp_ttl_minutes))
        try:
            emailer.send_code(email, code, settings.otp_ttl_minutes, purpose="password reset")
        except emailer.EmailError as e:
            store.invalidate_resets(email)
            return Result(False, str(e))
    return Result(True, "If this account exists, a reset code has been sent.")


def finish_reset(store, email, code, new_password, now=None):
    now = now or utcnow()
    email = security.normalize_email(email)
    code = (code or "").strip()
    problem = security.password_problem(new_password)
    if problem:
        return Result(False, problem)
    if not (code.isdigit() and len(code) == 6):
        return Result(False, "Enter the 6-digit code.")
    pending = store.latest_reset(email)
    if not pending or pending["expires_at"] <= now:
        return Result(False, BAD_CODE)
    if pending["attempts"] >= settings.otp_max_attempts:
        store.mark_reset_used(pending["id"])
        return Result(False, "Too many wrong attempts. Request a new code.")
    if not security.check_code(email, code, pending["code_hash"]):
        store.bump_reset_attempts(pending["id"])
        return Result(False, BAD_CODE)
    store.mark_reset_used(pending["id"])
    store.set_password(email, security.hash_password(new_password))
    store.delete_user_sessions(email)  # log out everywhere
    return Result(True, "Password changed. Please log in.")


# ---------- persistent sessions ----------
def _th(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(store, user_id, now=None):
    now = now or utcnow()
    token = secrets.token_urlsafe(32)
    store.create_session(user_id, _th(token), now + timedelta(days=settings.session_days))
    return token


def user_from_session(store, token):
    if not token or len(token) > 100:
        return None
    row = store.get_session_user(_th(token))
    return {"id": row["id"], "email": row["email"]} if row else None


def end_session(store, token):
    if token:
        store.delete_session(_th(token))


def is_admin(email):
    return security.normalize_email(email) in settings.admin_emails
