"""
Pydantic v2 request/response schemas for all API endpoints.

Strict validation, clear documentation, automatic OpenAPI generation.
"""

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


# ============================================================
# Request Schemas
# ============================================================


class WebhookMessage(BaseModel):
    """Inner message from Google Pub/Sub envelope."""
    data: str = Field(..., description="Base64-encoded notification data")
    message_id: Optional[str] = Field(None, alias="messageId")
    publish_time: Optional[str] = Field(None, alias="publishTime")


class WebhookRequest(BaseModel):
    """Google Pub/Sub push notification envelope."""
    message: WebhookMessage
    subscription: Optional[str] = None


class ProcessEmailRequest(BaseModel):
    """Manual email processing trigger."""
    gmail_message_id: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Gmail message ID to process",
    )
    custom_instruction: Optional[str] = Field(
        None,
        max_length=5000,
        description="Custom LLM analysis instruction (overrides default)",
    )


class ProcessPDFRequest(BaseModel):
    """Metadata for PDF upload processing (fields come via form data)."""
    custom_instruction: Optional[str] = Field(
        None,
        max_length=5000,
        description="Custom LLM analysis instruction",
    )
    email_context: Optional[str] = Field(
        None,
        max_length=10000,
        description="Optional email context to include in prompt",
    )


# ============================================================
# Response Schemas
# ============================================================


class EmailRecordResponse(BaseModel):
    """Full email record response."""
    id: UUID
    gmail_message_id: Optional[str] = None
    gmail_history_id: Optional[str] = None
    gmail_thread_id: Optional[str] = None
    sender: Optional[str] = None
    recipient: Optional[str] = None
    subject: Optional[str] = None
    email_date: Optional[datetime] = None
    body_text: Optional[str] = None
    pdf_filename: Optional[str] = None
    pdf_text: Optional[str] = None
    pdf_metadata: Optional[dict] = None
    llm_prompt: Optional[str] = None
    llm_response: Optional[str] = None
    llm_structured_output: Optional[dict] = None
    llm_model_used: Optional[str] = None
    llm_tokens_input: Optional[int] = None
    llm_tokens_output: Optional[int] = None
    llm_latency_seconds: Optional[float] = None
    status: str
    error_message: Optional[str] = None
    retry_count: int = 0
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class EmailRecordSummary(BaseModel):
    """Compact summary for list views."""
    id: UUID
    gmail_message_id: Optional[str] = None
    sender: Optional[str] = None
    subject: Optional[str] = None
    status: str
    pdf_filename: Optional[str] = None
    llm_model_used: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class PaginatedResponse(BaseModel):
    """Paginated list of email records."""
    items: list[EmailRecordSummary]
    total: int
    page: int
    page_size: int
    total_pages: int


class StatsResponse(BaseModel):
    """Aggregate processing statistics."""
    total_records: int = 0
    by_status: dict[str, int] = Field(default_factory=dict)
    avg_llm_latency_seconds: Optional[float] = None
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    records_last_24h: int = 0
    records_last_7d: int = 0


class HealthResponse(BaseModel):
    """Health check response."""
    status: str = "healthy"
    database: str = "connected"
    redis: str = "connected"
    dummy_mode: bool = False
    version: str = "1.0.0"


class PDFExtractResponse(BaseModel):
    """Response for PDF text extraction endpoint."""
    filename: str
    total_pages: int
    extraction_method: str
    full_text: str
    pages: list[dict[str, Any]]
    errors: list[str] = Field(default_factory=list)


class TaskQueuedResponse(BaseModel):
    """Response when a task has been queued for processing."""
    message: str
    task_id: str
    record_id: Optional[str] = None


class ErrorResponse(BaseModel):
    """Standard error response."""
    detail: str
    error_type: Optional[str] = None
