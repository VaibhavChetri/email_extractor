"""
Gmail API service.

Handles all Gmail interactions:
- Fetching new messages via history API
- Reading full email content
- Downloading PDF attachments
- Setting up push notification watch

When DUMMY_MODE=true, all calls delegate to dummy_gmail.py.
"""

import base64
import email.utils
from datetime import datetime, timezone
from typing import Optional

from app.core.config import get_settings
from app.core.logging_config import get_logger
from app.services import dummy_gmail

logger = get_logger(__name__)


class GmailService:
    """
    Gmail API client with automatic dummy mode delegation.

    Usage:
        service = GmailService()
        messages = service.get_new_messages(history_id="12345")
        email_data = service.fetch_email(message_id="abc123")
    """

    def __init__(self):
        self.settings = get_settings()
        self._gmail_client = None

    def _get_gmail_client(self):
        """
        Lazy-initialize the Gmail API client.
        Only called in production mode.
        """
        if self._gmail_client is not None:
            return self._gmail_client

        if self.settings.is_dummy_mode:
            return None

        try:
            import json
            from google.oauth2.credentials import Credentials
            from googleapiclient.discovery import build

            # Load credentials
            if self.settings.gmail_token_json:
                creds_data = json.loads(self.settings.gmail_token_json)
                creds = Credentials.from_authorized_user_info(creds_data)
            else:
                raise ValueError(
                    "GMAIL_TOKEN_JSON not configured. "
                    "Run scripts/setup_gmail_watch.py first."
                )

            self._gmail_client = build("gmail", "v1", credentials=creds)
            logger.info("gmail_client_initialized")
            return self._gmail_client

        except Exception as e:
            logger.error("gmail_client_init_failed", error=str(e))
            raise

    def get_new_messages(self, history_id: Optional[str] = None) -> list[str]:
        """
        Get message IDs of new emails since history_id.

        In dummy mode: returns all dummy message IDs.
        In production: uses Gmail history.list API.
        """
        if self.settings.is_dummy_mode:
            logger.info("dummy_mode_get_messages", history_id=history_id)
            return dummy_gmail.get_new_message_ids(history_id)

        try:
            client = self._get_gmail_client()
            user_id = self.settings.gmail_user_email

            if history_id:
                # Get messages since history_id
                response = (
                    client.users()
                    .history()
                    .list(
                        userId=user_id,
                        startHistoryId=history_id,
                        historyTypes=["messageAdded"],
                    )
                    .execute()
                )

                message_ids = []
                for record in response.get("history", []):
                    for msg in record.get("messagesAdded", []):
                        message_ids.append(msg["message"]["id"])

                logger.info(
                    "gmail_history_fetched",
                    history_id=history_id,
                    message_count=len(message_ids),
                )
                return message_ids
            else:
                # Get recent unread messages
                response = (
                    client.users()
                    .messages()
                    .list(
                        userId=user_id,
                        q="is:unread",
                        maxResults=10,
                    )
                    .execute()
                )

                messages = response.get("messages", [])
                return [m["id"] for m in messages]

        except Exception as e:
            logger.error("gmail_get_messages_failed", error=str(e))
            raise

    def fetch_email(self, message_id: str) -> Optional[dict]:
        """
        Fetch full email content by message ID.

        Returns dict with keys:
            id, threadId, historyId, sender, recipient, subject,
            date, body_text, body_html, has_pdf, pdf_attachment

        In dummy mode: returns pre-defined dummy email.
        """
        if self.settings.is_dummy_mode:
            logger.info("dummy_mode_fetch_email", message_id=message_id)
            return dummy_gmail.fetch_email(message_id)

        try:
            client = self._get_gmail_client()
            user_id = self.settings.gmail_user_email

            message = (
                client.users()
                .messages()
                .get(userId=user_id, id=message_id, format="full")
                .execute()
            )

            return self._parse_gmail_message(message)

        except Exception as e:
            logger.error(
                "gmail_fetch_email_failed",
                message_id=message_id,
                error=str(e),
            )
            raise

    def download_attachment(
        self, message_id: str, attachment_id: str
    ) -> Optional[bytes]:
        """
        Download a PDF attachment by its attachment ID.

        In dummy mode: returns None (dummy PDF text used instead).
        In production: returns raw PDF bytes.
        """
        if self.settings.is_dummy_mode:
            logger.info("dummy_mode_download_attachment", message_id=message_id)
            return dummy_gmail.download_attachment(message_id, attachment_id)

        try:
            client = self._get_gmail_client()
            user_id = self.settings.gmail_user_email

            attachment = (
                client.users()
                .messages()
                .attachments()
                .get(userId=user_id, messageId=message_id, id=attachment_id)
                .execute()
            )

            data = attachment.get("data", "")
            pdf_bytes = base64.urlsafe_b64decode(data)

            logger.info(
                "attachment_downloaded",
                message_id=message_id,
                size_bytes=len(pdf_bytes),
            )
            return pdf_bytes

        except Exception as e:
            logger.error(
                "gmail_download_attachment_failed",
                message_id=message_id,
                error=str(e),
            )
            raise

    def setup_watch(self) -> dict:
        """
        Register Gmail push notifications via Pub/Sub.

        Must be renewed every 7 days (Celery Beat does this every 6).
        Returns watch response with historyId and expiration.
        """
        if self.settings.is_dummy_mode:
            logger.info("dummy_mode_setup_watch")
            return {
                "historyId": "99999",
                "expiration": "9999999999999",
            }

        try:
            client = self._get_gmail_client()
            user_id = self.settings.gmail_user_email
            topic = self.settings.google_pubsub_topic

            request_body = {
                "topicName": topic,
                "labelIds": ["INBOX"],
            }

            response = (
                client.users()
                .watch(userId=user_id, body=request_body)
                .execute()
            )

            logger.info(
                "gmail_watch_registered",
                history_id=response.get("historyId"),
                expiration=response.get("expiration"),
            )
            return response

        except Exception as e:
            logger.error("gmail_watch_setup_failed", error=str(e))
            raise

    def _parse_gmail_message(self, message: dict) -> dict:
        """
        Parse raw Gmail API message into our standard format.
        Extracts headers, body (text/html), and PDF attachment info.
        """
        headers = {}
        for h in message.get("payload", {}).get("headers", []):
            headers[h["name"].lower()] = h["value"]

        # Parse body
        body_text = ""
        body_html = ""
        pdf_attachment = None

        payload = message.get("payload", {})
        parts = payload.get("parts", [])

        if not parts:
            # Single-part message
            parts = [payload]

        for part in self._flatten_parts(parts):
            mime_type = part.get("mimeType", "")
            body_data = part.get("body", {}).get("data", "")

            if mime_type == "text/plain" and body_data:
                body_text = base64.urlsafe_b64decode(body_data).decode(
                    "utf-8", errors="replace"
                )
            elif mime_type == "text/html" and body_data:
                body_html = base64.urlsafe_b64decode(body_data).decode(
                    "utf-8", errors="replace"
                )
            elif mime_type == "application/pdf":
                pdf_attachment = {
                    "filename": part.get("filename", "attachment.pdf"),
                    "attachment_id": part.get("body", {}).get("attachmentId"),
                    "size": part.get("body", {}).get("size", 0),
                }

        # Parse date
        date_str = headers.get("date", "")
        email_date = None
        if date_str:
            try:
                parsed = email.utils.parsedate_to_datetime(date_str)
                email_date = parsed.isoformat()
            except Exception:
                email_date = date_str

        return {
            "id": message["id"],
            "threadId": message.get("threadId"),
            "historyId": message.get("historyId"),
            "sender": headers.get("from", ""),
            "recipient": headers.get("to", ""),
            "subject": headers.get("subject", ""),
            "date": email_date,
            "body_text": body_text,
            "body_html": body_html,
            "has_pdf": pdf_attachment is not None,
            "pdf_attachment": pdf_attachment,
        }

    def _flatten_parts(self, parts: list) -> list:
        """Recursively flatten multi-part MIME message parts."""
        result = []
        for part in parts:
            if part.get("parts"):
                result.extend(self._flatten_parts(part["parts"]))
            else:
                result.append(part)
        return result


# --- Module-level singleton ---
_gmail_service: Optional[GmailService] = None


def get_gmail_service() -> GmailService:
    """Get or create GmailService singleton."""
    global _gmail_service
    if _gmail_service is None:
        _gmail_service = GmailService()
    return _gmail_service
