"""
API routes for the Email-to-LLM Processing Pipeline.

Endpoints:
  POST /api/v1/process-email   — Manual trigger by Gmail message ID
  POST /api/v1/process-pdf     — Upload PDF for LLM analysis
  POST /api/v1/extract-pdf     — Upload PDF, get extracted text only
  GET  /api/v1/results         — Paginated list of records
  GET  /api/v1/results/{id}    — Single record detail
  GET  /api/v1/stats           — Aggregate statistics
  GET  /api/v1/health          — Health check (DB + Redis)
"""

import base64
import math
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

import redis
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_async_session
from app.models.email_record import EmailRecord, ProcessingStatus
from app.schemas.email import (
    EmailRecordResponse,
    EmailRecordSummary,
    ErrorResponse,
    HealthResponse,
    PaginatedResponse,
    PDFExtractResponse,
    ProcessEmailRequest,
    StatsResponse,
    TaskQueuedResponse,
)
from app.services.llm_service import build_xml_prompt, call_llm, parse_llm_json
from app.services.pdf_service import extract_from_bytes
from app.core.logging_config import get_logger
from app.workers.tasks import process_single_email, process_uploaded_pdf

logger = get_logger(__name__)
router = APIRouter(tags=["Pipeline"])


# ============================================================
# POST /api/v1/process-email — Manual Trigger
# ============================================================

@router.post(
    "/process-email",
    response_model=TaskQueuedResponse,
    summary="Process Email by Message ID",
    description="Manually trigger processing of a specific Gmail message.",
    responses={409: {"model": ErrorResponse}},
)
async def process_email_endpoint(
    request: ProcessEmailRequest,
    db: AsyncSession = Depends(get_async_session),
):
    """Queue a specific email for processing."""
    # Deduplication check
    result = await db.execute(
        select(EmailRecord).where(
            EmailRecord.gmail_message_id == request.gmail_message_id
        )
    )
    existing = result.scalar_one_or_none()

    if existing:
        raise HTTPException(
            status_code=409,
            detail=f"Email already processed: {request.gmail_message_id} "
                   f"(status: {existing.status})",
        )

    # Queue Celery task
    task = process_single_email.delay(
        message_id=request.gmail_message_id,
        custom_instruction=request.custom_instruction,
    )

    logger.info(
        "email_processing_queued",
        message_id=request.gmail_message_id,
        task_id=task.id,
    )

    return TaskQueuedResponse(
        message=f"Email {request.gmail_message_id} queued for processing",
        task_id=task.id,
    )


# ============================================================
# POST /api/v1/process-pdf — Upload PDF for LLM Analysis
# ============================================================

@router.post(
    "/process-pdf",
    response_model=TaskQueuedResponse,
    summary="Upload PDF for LLM Analysis",
    description="Upload a PDF file to extract text and analyze with LLM.",
    responses={400: {"model": ErrorResponse}, 413: {"model": ErrorResponse}},
)
async def process_pdf_endpoint(
    file: UploadFile = File(..., description="PDF file to process"),
    custom_instruction: Optional[str] = Form(
        None, description="Custom LLM analysis instruction"
    ),
    email_context: Optional[str] = Form(
        None, description="Optional email context"
    ),
):
    """Upload a PDF for extraction + LLM analysis."""
    settings = get_settings()

    # Validate file type
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")

    # Read file
    content = await file.read()

    # Validate size
    if len(content) > settings.max_pdf_size_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"PDF exceeds maximum size of {settings.max_pdf_size_mb}MB",
        )

    # Encode for Celery (JSON serializable)
    pdf_b64 = base64.b64encode(content).decode("utf-8")

    # Queue task
    task = process_uploaded_pdf.delay(
        pdf_b64=pdf_b64,
        filename=file.filename,
        custom_instruction=custom_instruction,
        email_context=email_context,
    )

    logger.info(
        "pdf_processing_queued",
        filename=file.filename,
        size_bytes=len(content),
        task_id=task.id,
    )

    return TaskQueuedResponse(
        message=f"PDF '{file.filename}' queued for processing",
        task_id=task.id,
    )


# ============================================================
# POST /api/v1/extract-pdf — Extract Text Only (No LLM)
# ============================================================

@router.post(
    "/extract-pdf",
    response_model=PDFExtractResponse,
    summary="Extract PDF Text",
    description="Upload a PDF and get extracted text immediately (no LLM analysis).",
    responses={400: {"model": ErrorResponse}, 413: {"model": ErrorResponse}},
)
async def extract_pdf_endpoint(
    file: UploadFile = File(..., description="PDF file to extract text from"),
):
    """Extract text from PDF without LLM analysis."""
    settings = get_settings()

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")

    content = await file.read()

    if len(content) > settings.max_pdf_size_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"PDF exceeds maximum size of {settings.max_pdf_size_mb}MB",
        )

    # Extract directly (synchronous, no Celery)
    pdf_result = extract_from_bytes(content, file.filename)

    logger.info(
        "pdf_text_extracted",
        filename=file.filename,
        pages=pdf_result.total_pages,
        method=pdf_result.extraction_method,
    )

    return PDFExtractResponse(
        filename=pdf_result.filename,
        total_pages=pdf_result.total_pages,
        extraction_method=pdf_result.extraction_method,
        full_text=pdf_result.full_text,
        pages=[
            {
                "page_num": p.get("page_num"),
                "text": p.get("text", ""),
                "tables": p.get("tables", []),
            }
            for p in pdf_result.pages
        ],
        errors=pdf_result.errors,
    )


# ============================================================
# GET /api/v1/results — Paginated List
# ============================================================

@router.get(
    "/results",
    response_model=PaginatedResponse,
    summary="List Processing Results",
    description="Paginated list of all processed email records.",
)
async def list_results(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status: Optional[str] = Query(None, description="Filter by status"),
    db: AsyncSession = Depends(get_async_session),
):
    """Get paginated list of email records."""
    # Build query
    query = select(EmailRecord).order_by(EmailRecord.created_at.desc())
    count_query = select(func.count(EmailRecord.id))

    if status:
        try:
            status_enum = ProcessingStatus(status.upper())
            query = query.where(EmailRecord.status == status_enum)
            count_query = count_query.where(EmailRecord.status == status_enum)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid status: {status}. Valid values: "
                       f"{[s.value for s in ProcessingStatus]}",
            )

    # Get total count
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Paginate
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size)

    result = await db.execute(query)
    records = result.scalars().all()

    items = [
        EmailRecordSummary(
            id=r.id,
            gmail_message_id=r.gmail_message_id,
            sender=r.sender,
            subject=r.subject,
            status=r.status.value if isinstance(r.status, ProcessingStatus) else r.status,
            pdf_filename=r.pdf_filename,
            llm_model_used=r.llm_model_used,
            created_at=r.created_at,
            completed_at=r.completed_at,
        )
        for r in records
    ]

    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
    )


# ============================================================
# GET /api/v1/results/{id} — Single Record Detail
# ============================================================

@router.get(
    "/results/{record_id}",
    response_model=EmailRecordResponse,
    summary="Get Processing Result",
    description="Get full details of a specific processing record.",
    responses={404: {"model": ErrorResponse}},
)
async def get_result(
    record_id: UUID,
    db: AsyncSession = Depends(get_async_session),
):
    """Get a single email record by ID."""
    result = await db.execute(
        select(EmailRecord).where(EmailRecord.id == record_id)
    )
    record = result.scalar_one_or_none()

    if not record:
        raise HTTPException(status_code=404, detail=f"Record not found: {record_id}")

    return EmailRecordResponse(
        id=record.id,
        gmail_message_id=record.gmail_message_id,
        gmail_history_id=record.gmail_history_id,
        gmail_thread_id=record.gmail_thread_id,
        sender=record.sender,
        recipient=record.recipient,
        subject=record.subject,
        email_date=record.email_date,
        body_text=record.body_text,
        pdf_filename=record.pdf_filename,
        pdf_text=record.pdf_text,
        pdf_metadata=record.pdf_metadata,
        llm_prompt=record.llm_prompt,
        llm_response=record.llm_response,
        llm_structured_output=record.llm_structured_output,
        llm_model_used=record.llm_model_used,
        llm_tokens_input=record.llm_tokens_input,
        llm_tokens_output=record.llm_tokens_output,
        llm_latency_seconds=record.llm_latency_seconds,
        status=record.status.value if isinstance(record.status, ProcessingStatus) else record.status,
        error_message=record.error_message,
        retry_count=record.retry_count,
        created_at=record.created_at,
        updated_at=record.updated_at,
        completed_at=record.completed_at,
    )


# ============================================================
# GET /api/v1/stats — Aggregate Statistics
# ============================================================

@router.get(
    "/stats",
    response_model=StatsResponse,
    summary="Processing Statistics",
    description="Get aggregate statistics about email processing.",
)
async def get_stats(
    db: AsyncSession = Depends(get_async_session),
):
    """Get aggregate processing statistics."""
    now = datetime.now(timezone.utc)

    # Total records
    total_result = await db.execute(select(func.count(EmailRecord.id)))
    total_records = total_result.scalar() or 0

    # By status
    status_query = select(
        EmailRecord.status, func.count(EmailRecord.id)
    ).group_by(EmailRecord.status)
    status_result = await db.execute(status_query)
    by_status = {
        row[0].value if isinstance(row[0], ProcessingStatus) else row[0]: row[1]
        for row in status_result.all()
    }

    # Average LLM latency
    avg_latency_result = await db.execute(
        select(func.avg(EmailRecord.llm_latency_seconds)).where(
            EmailRecord.llm_latency_seconds.isnot(None)
        )
    )
    avg_latency = avg_latency_result.scalar()

    # Total tokens
    tokens_result = await db.execute(
        select(
            func.coalesce(func.sum(EmailRecord.llm_tokens_input), 0),
            func.coalesce(func.sum(EmailRecord.llm_tokens_output), 0),
        )
    )
    tokens_row = tokens_result.one()
    total_input_tokens = tokens_row[0]
    total_output_tokens = tokens_row[1]

    # Records last 24h
    result_24h = await db.execute(
        select(func.count(EmailRecord.id)).where(
            EmailRecord.created_at >= now - timedelta(hours=24)
        )
    )
    records_24h = result_24h.scalar() or 0

    # Records last 7d
    result_7d = await db.execute(
        select(func.count(EmailRecord.id)).where(
            EmailRecord.created_at >= now - timedelta(days=7)
        )
    )
    records_7d = result_7d.scalar() or 0

    return StatsResponse(
        total_records=total_records,
        by_status=by_status,
        avg_llm_latency_seconds=round(avg_latency, 3) if avg_latency else None,
        total_input_tokens=total_input_tokens,
        total_output_tokens=total_output_tokens,
        records_last_24h=records_24h,
        records_last_7d=records_7d,
    )


# ============================================================
# GET /api/v1/health — Health Check
# ============================================================

@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health Check",
    description="Check connectivity to PostgreSQL and Redis.",
)
async def health_check(
    db: AsyncSession = Depends(get_async_session),
):
    """Check database and Redis connectivity."""
    settings = get_settings()

    # Check database
    db_status = "connected"
    try:
        await db.execute(select(func.now()))
    except Exception as e:
        db_status = f"error: {str(e)}"

    # Check Redis
    redis_status = "connected"
    try:
        r = redis.from_url(settings.redis_url)
        r.ping()
        r.close()
    except Exception as e:
        redis_status = f"error: {str(e)}"

    overall = "healthy" if (
        db_status == "connected" and redis_status == "connected"
    ) else "degraded"

    return HealthResponse(
        status=overall,
        database=db_status,
        redis=redis_status,
        dummy_mode=settings.dummy_mode,
        version=settings.app_version,
    )
