import logging
import smtplib
import ssl
from email.message import EmailMessage
from typing import Optional

from backend.app.config import settings

logger = logging.getLogger(__name__)


def send_otp_email(to_email: str, full_name: str, otp_code: str, purpose: str = "email_verification") -> Optional[str]:
    """
    Send a 6-digit OTP via configured SMTP server.
    In development without SMTP configured, logs safely and returns a dev preview hint
    so the verification flow remains testable end-to-end.
    """
    subject = (
        "Verify your CodeCraft Academy account"
        if purpose == "email_verification"
        else "Reset your CodeCraft Academy password"
    )
    action_label = "verify your email address" if purpose == "email_verification" else "reset your password"
    body = (
        f"Hello {full_name},\n\n"
        f"Use the following 6-digit verification code to {action_label}:\n\n"
        f"    {otp_code}\n\n"
        f"This code expires in {settings.OTP_EXPIRY_MINUTES} minutes.\n"
        f"If you did not request this, you can safely ignore this email.\n\n"
        f"— CodeCraft Academy"
    )

    smtp_host = settings.SMTP_HOST.strip()
    if smtp_host and settings.SMTP_USER.strip() and settings.SMTP_PASSWORD.strip():
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = settings.SMTP_FROM.strip() or settings.SMTP_USER.strip()
        msg["To"] = to_email
        msg.set_content(body)

        try:
            if settings.SMTP_PORT == 465:
                with smtplib.SMTP_SSL(
                    smtp_host,
                    settings.SMTP_PORT,
                    timeout=10,
                    context=ssl.create_default_context(),
                ) as server:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(smtp_host, settings.SMTP_PORT, timeout=10) as server:
                    if settings.SMTP_USE_TLS:
                        server.starttls(context=ssl.create_default_context())
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                    server.send_message(msg)
            return None
        except Exception as exc:
            logger.exception("SMTP delivery failed for %s: %s", to_email, exc)
            if settings.ENVIRONMENT.lower() == "production":
                raise RuntimeError("Unable to deliver verification email at this time.") from exc

    if settings.ENVIRONMENT.lower() == "production":
        raise RuntimeError("Email delivery is not configured.")

    logger.info("DEV OTP preview generated for %s (%s)", to_email, purpose)
    return otp_code
