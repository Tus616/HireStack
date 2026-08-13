import asyncio
import logging
import smtplib
from email.message import EmailMessage
from typing import Dict

from backend.config import settings
from backend.tools.email import EmailTool

logger = logging.getLogger(__name__)


class EmailDeliveryError(RuntimeError):
    """Raised when transactional email cannot be delivered."""


async def send_transactional_email(to_email: str, subject: str, body: str) -> Dict[str, str]:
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
        logger.warning("SMTP transactional email delivery failed: %s.", exc.__class__.__name__)
        raise EmailDeliveryError("Email delivery failed.") from exc
