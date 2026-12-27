import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

BREVO_SEND_URL = "https://api.brevo.com/v3/smtp/email"
EMAIL_TIMEOUT_SECONDS = 15


def _send_with_brevo(to_email: str, subject: str, html_content: str, text_content: Optional[str]) -> bool:
    """Send an email through Brevo's HTTPS API. The sender must be verified in Brevo."""
    if not settings.SMTP_FROM_EMAIL:
        logger.warning("SMTP_FROM_EMAIL not set. Email not sent.")
        return False

    payload = {
        "sender": {"name": settings.SMTP_FROM_NAME, "email": settings.SMTP_FROM_EMAIL.strip()},
        "to": [{"email": to_email}],
        "subject": subject,
        "htmlContent": html_content,
    }
    if text_content:
        payload["textContent"] = text_content

    try:
        response = httpx.post(
            BREVO_SEND_URL,
            json=payload,
            headers={"api-key": settings.BREVO_API_KEY.strip(), "accept": "application/json"},
            timeout=EMAIL_TIMEOUT_SECONDS,
        )
    except Exception as e:
        logger.error(f"Failed to reach Brevo: {type(e).__name__}")
        return False

    if not response.is_success:
        logger.error(f"Brevo rejected the email (HTTP {response.status_code}): {response.text[:300]}")
        return False

    logger.info(f"Email accepted by Brevo for {to_email}")
    return True


def send_email(
    to_email: str,
    subject: str,
    html_content: str,
    text_content: Optional[str] = None
) -> bool:
    """
    Send an email through Brevo when BREVO_API_KEY is set, otherwise through SMTP.
    Returns True if successful, False otherwise.
    """
    if settings.BREVO_API_KEY:
        return _send_with_brevo(to_email, subject, html_content, text_content)

    if not settings.SMTP_HOST or not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        logger.warning("SMTP configuration not set. Email not sent.")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL or settings.SMTP_USER}>"
        msg["To"] = to_email

        if text_content:
            part_text = MIMEText(text_content, "plain")
            msg.attach(part_text)

        part_html = MIMEText(html_content, "html")
        msg.attach(part_html)

        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
            if settings.SMTP_USE_TLS:
                server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)

        logger.info(f"Email sent successfully to {to_email}")
        return True

    except Exception as e:
        logger.error(f"Failed to send email to {to_email}: {str(e)}")
        return False


def _send_otp(to_email: str, otp: str, expiry_minutes: int, title: str, purpose: str, ignore_note: str) -> bool:
    subject = f"Examination Portal - {title}"

    text_content = f"""Your {purpose} OTP is: {otp}

This OTP will expire in {expiry_minutes} minutes.
{ignore_note}"""

    html_content = f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
            <h2 style="color: #2c3e50;">{title}</h2>
            <p>Your {purpose} OTP is:</p>
            <div style="background: #f8f9fa; padding: 20px; text-align: center; border-radius: 5px; margin: 20px 0;">
                <span style="font-size: 32px; font-weight: bold; letter-spacing: 5px; color: #007bff;">{otp}</span>
            </div>
            <p>This OTP will expire in <strong>{expiry_minutes} minutes</strong>.</p>
            <p>{ignore_note}</p>
            <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
            <p style="font-size: 12px; color: #777;">This is an automated message from Examination Portal. Please do not reply.</p>
        </div>
    </body>
    </html>
    """

    return send_email(to_email, subject, html_content, text_content)


def send_otp_email(to_email: str, otp: str, expiry_minutes: int) -> bool:
    """Send OTP email for password reset."""
    return _send_otp(
        to_email, otp, expiry_minutes,
        title="Password Reset OTP",
        purpose="password reset",
        ignore_note="If you did not request a password reset, you can ignore this email.",
    )


def send_signup_otp_email(to_email: str, otp: str, expiry_minutes: int) -> bool:
    """Send OTP email that verifies a new user's address."""
    return _send_otp(
        to_email, otp, expiry_minutes,
        title="Verify Your Email",
        purpose="account verification",
        ignore_note="If you did not try to create an account, you can ignore this email.",
    )
