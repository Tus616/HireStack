import logging
import asyncio
import base64
from email.mime.text import MIMEText
from typing import Any, Dict
from backend.tools.base import BaseTool
from backend.config import settings
from backend.tools.google_oauth import build_google_services, google_credentials_path

logger = logging.getLogger(__name__)


def _build_google_services(allow_interactive: bool = False):
    """
    Builds and returns authenticated Gmail, Docs, and Drive API service objects.
    """
    return build_google_services(allow_interactive=allow_interactive)


class EmailTool(BaseTool):
    """
    Tool to send evaluation report emails using the Gmail API.

    How it works:
    1. Builds a MIME email message (plain text).
    2. Base64url-encodes the message (required by Gmail API).
    3. Calls gmail.users().messages().send() to deliver the email.

    Setup required (one-time):
    1. Enable Gmail API in Google Cloud Console.
    2. Create OAuth2 credentials (Desktop App type).
    3. Download credentials.json to the project root.
    4. On first run, a browser window opens for login → generates token.json.
    """
    name: str = "EmailTool"
    description: str = "Sends evaluation report emails to recruiters using the Gmail API."

    async def run(self, to_email: str, subject: str, body: str, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        """
        Send an email via Gmail API.

        Args:
            to_email: Recipient email address.
            subject: Email subject line.
            body: Plain text email body.

        Returns:
            Dict with delivery status and Gmail message ID.
        """
        logger.info(f"EmailTool sending message to: {to_email}")
        from_email = settings.GMAIL_SENDER_EMAIL

        if not settings.ENABLE_EXTERNAL_TOOL_WRITES:
            logger.info("EmailTool skipped because ENABLE_EXTERNAL_TOOL_WRITES is false.")
            return {
                "to": to_email,
                "subject": subject,
                "sent_status": "skipped",
                "message": "Email sending is disabled by ENABLE_EXTERNAL_TOOL_WRITES."
            }

        # Check if credentials file exists before attempting
        credentials_path = google_credentials_path()
        if not credentials_path.exists():
            logger.warning(
                f"Gmail credentials.json not found. Email was not sent to {to_email}."
            )
            return {
                "to": to_email,
                "subject": subject,
                "sent_status": "failed",
                "error": "Gmail credentials file is not configured."
            }

        try:
            # Build the MIME message
            mime_message = MIMEText(body)
            mime_message["to"] = to_email
            mime_message["from"] = from_email
            mime_message["subject"] = subject

            # Encode to base64url format (Gmail API requirement)
            raw_message = base64.urlsafe_b64encode(
                mime_message.as_bytes()
            ).decode("utf-8")

            # Send via Gmail API (run in thread to keep async)
            def _send():
                services = _build_google_services()
                gmail_service = services["gmail"]
                result = gmail_service.users().messages().send(
                    userId="me",
                    body={"raw": raw_message}
                ).execute()
                return result

            result = await asyncio.to_thread(_send)

            logger.info(f"Email sent successfully via Gmail API. Message ID: {result.get('id')}")
            return {
                "to": to_email,
                "subject": subject,
                "sent_status": "delivered",
                "gmail_message_id": result.get("id"),
                "message": "Email sent successfully via Gmail API."
            }

        except FileNotFoundError as e:
            logger.error(f"EmailTool: {e}")
            return {
                "to": to_email,
                "subject": subject,
                "sent_status": "failed",
                "error": str(e)
            }
        except Exception as e:
            logger.error(f"EmailTool Gmail API call failed: {e}")
            return {
                "to": to_email,
                "subject": subject,
                "sent_status": "failed",
                "error": str(e)
            }
