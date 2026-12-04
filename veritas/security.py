"""Password hashing, one-time codes and input validation."""
import hashlib
import hmac
import re
import secrets

from .config import settings

try:
    from argon2 import PasswordHasher
    from argon2.exceptions import InvalidHashError, VerificationError
    _ARGON = PasswordHasher()
except ImportError:  # fallback keeps tests runnable; install argon2-cffi in real use
    _ARGON = None

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$")


def normalize_email(email):
    return (email or "").strip().lower()


def valid_email(email):
    e = normalize_email(email)
    return len(e) <= 254 and ".." not in e and bool(EMAIL_RE.match(e))


def password_problem(pw):
    """Returns a message if the password is too weak, else None."""
    if len(pw or "") < 10:
        return "Password must be at least 10 characters."
    if len(pw) > 128:
        return "Password is too long (max 128 characters)."
    if not (re.search(r"[A-Za-z]", pw) and re.search(r"\d", pw)):
        return "Password must contain letters and at least one digit."
    return None


def hash_password(pw):
    if _ARGON:
        return _ARGON.hash(pw)
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(pw, stored):
    try:
        if stored.startswith("scrypt$"):
            _, salt, dk = stored.split("$")
            new = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
            return hmac.compare_digest(new.hex(), dk)
        if _ARGON:
            return _ARGON.verify(stored, pw)
    except Exception:
        return False
    return False


def new_code():
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_code(email, code):
    """HMAC of the code, bound to the email. The plain code is never stored."""
    key = (settings.otp_pepper or "dev-only-pepper").encode()
    return hmac.new(key, f"{normalize_email(email)}:{code}".encode(), hashlib.sha256).hexdigest()


def check_code(email, code, stored_hash):
    return hmac.compare_digest(hash_code(email, (code or "").strip()), stored_hash)
