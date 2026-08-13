import asyncio
import logging
import smtplib
from email.message import EmailMessage
from typing import Dict

import httpx

from backend.config import settings
from backend.tools.email import EmailTool

logger = logging.getLogger(__name__)


class EmailDeliveryError(RuntimeError):
    """Raised when transactional email cannot be delivered."""


async def send_transactional_email(to_email: str, subject: str, body: str) -> Dict[str, str]:
    if settings.EMAIL_PROVIDER_HTTP_URL and settings.EMAIL_PROVIDER_API_KEY:
        return await _send_http_provider_email(to_email, subject, body)

    if settings.SMTP_HOST and settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
        return await _send_smtp_email(to_email, subject, body)

    result = await EmailTool().run(to_email=to_email, subject=subject, body=body)
    if result.get("sent_status") != "delivered":
        logger.warning("Transactional email delivery failed or skipped for %s.", to_email)
        raise EmailDeliveryError("Email delivery is not configured.")
    return {"provider": "gmail_api", "status": "delivered"}


async def _send_smtp_email(to_email: str, subject: str, body: str) -> Dict[str, str]:
    def _send() -> None:
        message = EmailMessage()
        message["To"] = to_email
        message["From"] = settings.SMTP_FROM_EMAIL or settings.SMTP_USERNAME
        message["Subject"] = subject
        message.set_content(body)

        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
            if settings.SMTP_USE_TLS:
                server.starttls()
            server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(message)

    try:
        await asyncio.to_thread(_send)
        return {"provider": "smtp", "status": "delivered"}
    except Exception as exc:
        if isinstance(exc, (smtplib.SMTPAuthenticationError, smtplib.SMTPNotSupportedError)):
            reason = "SMTP authentication failed"
        elif isinstance(exc, (TimeoutError, smtplib.SMTPServerDisconnected)):
            reason = "SMTP connection failed"
        else:
            reason = "SMTP provider error"
        logger.warning("%s: %s.", reason, exc.__class__.__name__)
        raise EmailDeliveryError("Email delivery failed.") from exc


async def _send_http_provider_email(to_email: str, subject: str, body: str) -> Dict[str, str]:
    payload = {
        "to": to_email,
        "from": settings.EMAIL_PROVIDER_FROM_EMAIL or settings.SMTP_FROM_EMAIL or settings.GMAIL_SENDER_EMAIL,
        "subject": subject,
        "text": body,
    }
    headers = {"Authorization": f"Bearer {settings.EMAIL_PROVIDER_API_KEY}"}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(settings.EMAIL_PROVIDER_HTTP_URL, json=payload, headers=headers)
            response.raise_for_status()
        return {"provider": "http", "status": "delivered"}
    except httpx.TimeoutException as exc:
        logger.warning("Email provider timeout.")
        raise EmailDeliveryError("Email provider timeout.") from exc
    except httpx.HTTPStatusError as exc:
        logger.warning("Email provider HTTP error: %s.", exc.response.status_code)
        raise EmailDeliveryError("Email provider HTTP error.") from exc
    except httpx.HTTPError as exc:
        logger.warning("Email provider connection failed: %s.", exc.__class__.__name__)
        raise EmailDeliveryError("Email provider connection failed.") from exc
