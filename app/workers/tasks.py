"""
Celery pipeline tasks.

Four tasks forming the email processing pipeline:
1. process_email_notification — handle Gmail webhook, deduplicate, queue per-email tasks
2. process_single_email — full pipeline: fetch → extract → prompt → LLM → store
3. process_uploaded_pdf — handle direct PDF upload: extract → prompt → LLM → store
4. renew_gmail_watch — periodic Gmail push notification renewal

All tasks use sync database sessions (Celery workers are synchronous).
"""

import base64
import uuid
from datetime import datetime, timezone

from celery import Task
from celery.utils.log import get_task_logger
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import get_sync_session_factory
from app.models.email_record import EmailRecord, ProcessingStatus
from app.services.gmail_service import get_gmail_service
from app.services.llm_service import build_xml_prompt, call_llm_sync, parse_llm_json
from app.services.pdf_service import (
    PDFExtractionResult,
    extract_from_bytes,
    extract_from_dummy,
)
from app.workers.celery_app import celery_app

logger = get_task_logger(__name__)


# ============================================================
# Helper: Get Sync DB Session
# ============================================================

def _get_session():
    """Create a sync database session for Celery tasks."""
    factory = get_sync_session_factory()
    return factory()


def _update_status(
    session,
    record: EmailRecord,
    status: ProcessingStatus,
    error: str = None,
):
    """Update record status and optionally set error."""
    record.status = status.value  # Store as string
    record.updated_at = datetime.now(timezone.utc)
    if error:
        record.error_message = error
    if status == ProcessingStatus.COMPLETED:
        record.completed_at = datetime.now(timezone.utc)
    session.commit()


# ============================================================
# Task 1: Process Email Notification
# ============================================================

@celery_app.task(
    name="app.workers.tasks.process_email_notification",
    bind=True,
    max_retries=3,
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
)
def process_email_notification(self: Task, history_id: str):
    """
    Handle Gmail push notification.

    1. Get new message IDs since history_id
    2. For each message, check deduplication
    3. Queue process_single_email for new messages
    """
    logger.info(f"Processing email notification, history_id={history_id}")

    try:
        gmail = get_gmail_service()
        message_ids = gmail.get_new_messages(history_id)

        if not message_ids:
            logger.info("No new messages found")
            return {"status": "no_new_messages", "history_id": history_id}

        queued_count = 0
        skipped_count = 0
        session = _get_session()

        try:
            for msg_id in message_ids:
                # Deduplication check
                existing = session.execute(
                    select(EmailRecord).where(
                        EmailRecord.gmail_message_id == msg_id
                    )
                ).scalar_one_or_none()

                if existing:
                    logger.info(f"Skipping duplicate message: {msg_id}")
                    skipped_count += 1
                    continue

                # Queue individual processing
                process_single_email.delay(
                    message_id=msg_id,
                    history_id=history_id,
                )
                queued_count += 1
                logger.info(f"Queued message for processing: {msg_id}")

        finally:
            session.close()

        result = {
            "status": "processed",
            "history_id": history_id,
            "total_messages": len(message_ids),
            "queued": queued_count,
            "skipped_duplicates": skipped_count,
        }
        logger.info(f"Notification processing complete: {result}")
        return result

    except Exception as exc:
        logger.error(f"Notification processing failed: {exc}")
        raise self.retry(exc=exc)


# ============================================================
# Task 2: Process Single Email
# ============================================================

@celery_app.task(
    name="app.workers.tasks.process_single_email",
    bind=True,
    max_retries=3,
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    time_limit=300,
    soft_time_limit=240,
)
def process_single_email(
    self: Task,
    message_id: str,
    history_id: str = None,
    custom_instruction: str = None,
):
    """
    Full email processing pipeline.

    Steps:
    1. Create DB record (dedup check)
    2. Fetch email via Gmail API
    3. Download & extract PDF
    4. Build XML prompt
    5. Call LLM
    6. Parse & store result
    """
    logger.info(f"Starting pipeline for message: {message_id}")
    settings = get_settings()
    session = _get_session()

    try:
        # --- Step 1: Create record (dedup) ---
        existing = session.execute(
            select(EmailRecord).where(
                EmailRecord.gmail_message_id == message_id
            )
        ).scalar_one_or_none()

        if existing:
            logger.info(f"Duplicate detected, skipping: {message_id}")
            session.close()
            return {"status": "duplicate", "message_id": message_id}

        record = EmailRecord(
            id=uuid.uuid4(),
            gmail_message_id=message_id,
            gmail_history_id=history_id,
            status=ProcessingStatus.QUEUED.value,
        )
        session.add(record)
        session.commit()

        record_id = str(record.id)
        logger.info(f"Record created: {record_id}")

        # --- Step 2: Fetch email ---
        _update_status(session, record, ProcessingStatus.FETCHING)

        gmail = get_gmail_service()
        email_data = gmail.fetch_email(message_id)

        if not email_data:
            _update_status(
                session, record, ProcessingStatus.FAILED,
                error=f"Email not found: {message_id}",
            )
            session.close()
            return {"status": "not_found", "message_id": message_id}

        # Store email metadata
        record.gmail_thread_id = email_data.get("threadId")
        record.sender = email_data.get("sender")
        record.recipient = email_data.get("recipient")
        record.subject = email_data.get("subject")
        record.body_text = email_data.get("body_text")
        record.body_html = email_data.get("body_html")

        date_str = email_data.get("date")
        if date_str:
            try:
                record.email_date = datetime.fromisoformat(date_str)
            except (ValueError, TypeError):
                pass

        session.commit()
        logger.info(f"Email fetched: subject='{record.subject}'")

        # --- Step 3: Extract PDF ---
        _update_status(session, record, ProcessingStatus.EXTRACTING)

        pdf_result: PDFExtractionResult = None

        if email_data.get("has_pdf"):
            pdf_info = email_data.get("pdf_attachment", {})
            record.pdf_filename = pdf_info.get("filename")

            if settings.is_dummy_mode:
                # Use dummy PDF text
                pdf_result = extract_from_dummy(message_id)
            else:
                # Download and extract real PDF
                attachment_id = pdf_info.get("attachment_id")
                if attachment_id:
                    pdf_bytes = gmail.download_attachment(message_id, attachment_id)
                    if pdf_bytes:
                        pdf_result = extract_from_bytes(
                            pdf_bytes, pdf_info.get("filename", "document.pdf")
                        )

            if pdf_result:
                record.pdf_text = pdf_result.full_text
                record.pdf_metadata = pdf_result.to_dict()
                session.commit()
                logger.info(
                    f"PDF extracted: {pdf_result.total_pages} pages, "
                    f"method={pdf_result.extraction_method}"
                )

        # --- Step 4: Build prompt ---
        _update_status(session, record, ProcessingStatus.PROMPTING)

        prompt = build_xml_prompt(
            email_data=email_data,
            pdf_result=pdf_result,
            custom_instruction=custom_instruction,
        )
        record.llm_prompt = prompt
        session.commit()
        logger.info(f"Prompt built: {len(prompt)} chars")

        # --- Step 5: Call LLM ---
        _update_status(session, record, ProcessingStatus.LLM_PROCESSING)

        response_text, usage, latency = call_llm_sync(prompt)

        record.llm_response = response_text
        record.llm_model_used = settings.llm_model if settings.has_llm_key else "mock"
        record.llm_tokens_input = usage.get("input_tokens", 0)
        record.llm_tokens_output = usage.get("output_tokens", 0)
        record.llm_latency_seconds = latency
        session.commit()
        logger.info(f"LLM completed: latency={latency:.2f}s")

        # --- Step 6: Parse & complete ---
        structured_output = parse_llm_json(response_text)
        record.llm_structured_output = structured_output

        _update_status(session, record, ProcessingStatus.COMPLETED)

        result = {
            "status": "completed",
            "record_id": record_id,
            "message_id": message_id,
            "subject": record.subject,
            "llm_latency": latency,
            "has_structured_output": structured_output is not None,
        }
        logger.info(f"Pipeline complete: {result}")
        return result

    except Exception as exc:
        logger.error(f"Pipeline failed for {message_id}: {exc}")
        try:
            if record:
                record.retry_count = (record.retry_count or 0) + 1
                _update_status(
                    session, record, ProcessingStatus.FAILED,
                    error=str(exc),
                )
        except Exception:
            pass
        raise self.retry(exc=exc)

    finally:
        session.close()


# ============================================================
# Task 3: Process Uploaded PDF
# ============================================================

@celery_app.task(
    name="app.workers.tasks.process_uploaded_pdf",
    bind=True,
    max_retries=3,
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    time_limit=300,
    soft_time_limit=240,
)
def process_uploaded_pdf(
    self: Task,
    pdf_b64: str,
    filename: str = "uploaded.pdf",
    custom_instruction: str = None,
    email_context: str = None,
):
    """
    Process a directly uploaded PDF (no Gmail).

    Steps:
    1. Decode PDF bytes
    2. Extract text
    3. Build prompt (with optional email context)
    4. Call LLM
    5. Store result
    """
    logger.info(f"Processing uploaded PDF: {filename}")
    settings = get_settings()
    session = _get_session()

    try:
        # Create record
        record = EmailRecord(
            id=uuid.uuid4(),
            pdf_filename=filename,
            status=ProcessingStatus.QUEUED.value,
        )
        session.add(record)
        session.commit()
        record_id = str(record.id)

        # --- Decode PDF ---
        _update_status(session, record, ProcessingStatus.EXTRACTING)
        pdf_bytes = base64.b64decode(pdf_b64)

        # --- Extract text ---
        pdf_result = extract_from_bytes(pdf_bytes, filename)
        record.pdf_text = pdf_result.full_text
        record.pdf_metadata = pdf_result.to_dict()
        session.commit()

        logger.info(
            f"PDF extracted: {pdf_result.total_pages} pages, "
            f"method={pdf_result.extraction_method}"
        )

        # --- Build prompt ---
        _update_status(session, record, ProcessingStatus.PROMPTING)

        email_data = None
        if email_context:
            email_data = {
                "sender": "",
                "recipient": "",
                "subject": "Uploaded PDF",
                "date": "",
                "body_text": email_context,
            }

        prompt = build_xml_prompt(
            email_data=email_data,
            pdf_result=pdf_result,
            custom_instruction=custom_instruction,
        )
        record.llm_prompt = prompt
        session.commit()

        # --- Call LLM ---
        _update_status(session, record, ProcessingStatus.LLM_PROCESSING)

        response_text, usage, latency = call_llm_sync(prompt)

        record.llm_response = response_text
        record.llm_model_used = settings.llm_model if settings.has_llm_key else "mock"
        record.llm_tokens_input = usage.get("input_tokens", 0)
        record.llm_tokens_output = usage.get("output_tokens", 0)
        record.llm_latency_seconds = latency
        session.commit()

        # --- Parse & complete ---
        structured_output = parse_llm_json(response_text)
        record.llm_structured_output = structured_output

        _update_status(session, record, ProcessingStatus.COMPLETED)

        result = {
            "status": "completed",
            "record_id": record_id,
            "filename": filename,
            "pages": pdf_result.total_pages,
            "llm_latency": latency,
        }
        logger.info(f"PDF pipeline complete: {result}")
        return result

    except Exception as exc:
        logger.error(f"PDF pipeline failed for {filename}: {exc}")
        try:
            if record:
                record.retry_count = (record.retry_count or 0) + 1
                _update_status(
                    session, record, ProcessingStatus.FAILED,
                    error=str(exc),
                )
        except Exception:
            pass
        raise self.retry(exc=exc)

    finally:
        session.close()


# ============================================================
# Task 4: Renew Gmail Watch
# ============================================================

@celery_app.task(
    name="app.workers.tasks.renew_gmail_watch",
    bind=True,
    max_retries=3,
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
)
def renew_gmail_watch(self: Task):
    """
    Renew Gmail push notification watch.
    Must be called every 7 days (scheduled every 6 via Beat).
    """
    logger.info("Renewing Gmail watch subscription")

    try:
        gmail = get_gmail_service()
        response = gmail.setup_watch()

        logger.info(
            f"Gmail watch renewed: "
            f"historyId={response.get('historyId')}, "
            f"expiration={response.get('expiration')}"
        )

        return {
            "status": "renewed",
            "history_id": response.get("historyId"),
            "expiration": response.get("expiration"),
        }

    except Exception as exc:
        logger.error(f"Gmail watch renewal failed: {exc}")
        raise self.retry(exc=exc)
