"""
Gmail webhook endpoint.

POST /api/v1/gmail-webhook
  - Receives Google Pub/Sub push notifications
  - Validates the envelope format
  - Decodes the base64 notification data
  - Queues a Celery task for processing
  - Returns 200 immediately (<10s response)

In DUMMY_MODE, accepts any POST and processes dummy messages.
"""

import base64
import json

from fastapi import APIRouter, Request, Response

from app.core.config import get_settings
from app.core.logging_config import get_logger
from app.workers.tasks import process_email_notification, process_single_email

logger = get_logger(__name__)
router = APIRouter(tags=["Webhook"])


@router.post(
    "/gmail-webhook",
    status_code=200,
    summary="Gmail Push Notification Receiver",
    description=(
        "Receives push notifications from Google Cloud Pub/Sub when new "
        "emails arrive. Validates the envelope, queues processing, and "
        "returns 200 immediately."
    ),
)
async def gmail_webhook(request: Request):
    """
    Handle Gmail push notification via Pub/Sub.

    Google requires:
    - 200 response within 10 seconds (or it retries)
    - Idempotent handling (may receive duplicates)

    Flow:
    1. Parse Pub/Sub envelope
    2. Decode base64 data
    3. Extract historyId
    4. Queue Celery task
    5. Return 200 immediately
    """
    settings = get_settings()

    try:
        body = await request.json()
        logger.info("webhook_received", body_keys=list(body.keys()))
    except Exception as e:
        logger.warning("webhook_invalid_json", error=str(e))
        # Return 200 anyway — don't trigger Pub/Sub retries for malformed requests
        return {"status": "invalid_request", "error": "Invalid JSON body"}

    # --- Dummy Mode ---
    if settings.is_dummy_mode:
        logger.info("webhook_dummy_mode")

        # Queue processing for all dummy messages
        task = process_email_notification.delay(history_id="dummy_history")

        return {
            "status": "accepted",
            "mode": "dummy",
            "task_id": task.id,
            "message": "Dummy mode: queued processing for dummy emails",
        }

    # --- Production Mode ---
    try:
        # Parse Pub/Sub envelope
        message = body.get("message", {})
        data_b64 = message.get("data", "")

        if not data_b64:
            logger.warning("webhook_no_data")
            return {"status": "accepted", "message": "No data in notification"}

        # Decode notification
        data_bytes = base64.b64decode(data_b64)
        notification = json.loads(data_bytes.decode("utf-8"))

        email_address = notification.get("emailAddress", "")
        history_id = str(notification.get("historyId", ""))

        logger.info(
            "webhook_notification_parsed",
            email=email_address,
            history_id=history_id,
        )

        if not history_id:
            logger.warning("webhook_no_history_id")
            return {"status": "accepted", "message": "No historyId in notification"}

        # Queue processing
        task = process_email_notification.delay(history_id=history_id)

        logger.info(
            "webhook_task_queued",
            task_id=task.id,
            history_id=history_id,
        )

        return {
            "status": "accepted",
            "task_id": task.id,
            "history_id": history_id,
        }

    except Exception as e:
        logger.error("webhook_processing_error", error=str(e))
        # Still return 200 — we don't want Pub/Sub hammering us
        return {
            "status": "error",
            "error": str(e),
            "message": "Error processing notification, will not retry",
        }
