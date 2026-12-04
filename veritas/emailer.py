"""Configurable email delivery. Providers: 'console' (development) and 'smtp'.

Receiving the code proves the user can read that mailbox. It does NOT prove the
address is a Gmail (or any particular provider) account.
"""
import smtplib
from email.message import EmailMessage
import os

from .config import settings
from . import APP_NAME


class EmailError(Exception):
    pass


def send_code(to_email, code, ttl_minutes, purpose="verification"):
    subject = f"{APP_NAME} {purpose} code"
    body = (
        f"Your {APP_NAME} {purpose} code is: {code}\n\n"
        f"It expires in {ttl_minutes} minutes and can be used once.\n"
        "If you did not request it, ignore this email."
    )
    provider = settings.email_provider
    if provider == "console":
        print(f"[DEV EMAIL] {purpose} to={to_email} code={code}")  # development only
        return
    if provider == "smtp":
        host = os.getenv("SMTP_HOST", "")
        if not host:
            raise EmailError("SMTP_HOST is not configured.")
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = os.getenv("EMAIL_FROM", os.getenv("SMTP_USER", ""))
        msg["To"] = to_email
        msg.set_content(body)
        try:
            with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=15) as s:
                s.starttls()
                s.login(os.getenv("SMTP_USER", ""), os.getenv("SMTP_PASSWORD", ""))
                s.send_message(msg)
        except Exception as e:
            raise EmailError("Could not send the email. Check the SMTP settings.") from e
        return
    raise EmailError(f"Unknown EMAIL_PROVIDER '{provider}'. Use 'console' or 'smtp'.")
