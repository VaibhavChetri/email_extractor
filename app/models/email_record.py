"""
EmailRecord SQLAlchemy model and ProcessingStatus enum.

This is the single database table for the entire pipeline.
Every email processed goes through:
  QUEUED → FETCHING → EXTRACTING → PROMPTING → LLM_PROCESSING → COMPLETED | FAILED

Compatible with both PostgreSQL (production) and SQLite (local dev).
"""

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.types import TypeDecorator, CHAR

from app.core.database import Base


class ProcessingStatus(str, enum.Enum):
    """Pipeline processing states."""
    QUEUED = "QUEUED"
    FETCHING = "FETCHING"
    EXTRACTING = "EXTRACTING"
    PROMPTING = "PROMPTING"
    LLM_PROCESSING = "LLM_PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class UUIDType(TypeDecorator):
    """
    Platform-agnostic UUID type.
    Uses CHAR(36) for SQLite, native UUID for PostgreSQL.
    """
    impl = CHAR(36)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None:
            return str(value)
        return value

    def process_result_value(self, value, dialect):
        if value is not None:
            if not isinstance(value, uuid.UUID):
                return uuid.UUID(value)
        return value


class EmailRecord(Base):
    """
    Central record for each processed email.

    Tracks the full pipeline: Gmail fetch → PDF extraction → LLM analysis.
    Stores all intermediate outputs for debugging and auditing.
    """

    __tablename__ = "email_records"

    # --- Primary Key ---
    id = Column(
        UUIDType(),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False,
    )

    # --- Gmail Identifiers ---
    gmail_message_id = Column(
        String(255),
        unique=True,
        nullable=True,
        index=True,
        comment="Deduplication key — UNIQUE constraint prevents duplicate processing",
    )
    gmail_history_id = Column(String(255), nullable=True)
    gmail_thread_id = Column(String(255), nullable=True)

    # --- Email Metadata ---
    sender = Column(String(500), nullable=True, index=True)
    recipient = Column(String(500), nullable=True)
    subject = Column(String(1000), nullable=True)
    email_date = Column(DateTime(timezone=True), nullable=True)

    # --- Email Content ---
    body_text = Column(Text, nullable=True, comment="Cleaned plain-text body")
    body_html = Column(Text, nullable=True, comment="Raw HTML body")

    # --- PDF Data ---
    pdf_filename = Column(String(500), nullable=True)
    pdf_text = Column(Text, nullable=True, comment="Full extracted PDF text")
    pdf_metadata = Column(
        JSON,
        nullable=True,
        comment='{"pages": int, "extraction_method": str, "errors": [str]}',
    )

    # --- LLM Data ---
    llm_prompt = Column(Text, nullable=True, comment="Full XML prompt sent to LLM")
    llm_response = Column(Text, nullable=True, comment="Raw LLM response text")
    llm_structured_output = Column(
        JSON,
        nullable=True,
        comment="Parsed JSON from LLM response",
    )
    llm_model_used = Column(String(100), nullable=True)
    llm_tokens_input = Column(Integer, nullable=True)
    llm_tokens_output = Column(Integer, nullable=True)
    llm_latency_seconds = Column(Float, nullable=True)

    # --- Pipeline State (stored as String for SQLite compatibility) ---
    status = Column(
        String(50),
        nullable=False,
        default=ProcessingStatus.QUEUED.value,
        index=True,
    )
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, nullable=False, default=0)

    # --- Timestamps ---
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    completed_at = Column(DateTime(timezone=True), nullable=True)

    # --- Composite Indexes ---
    __table_args__ = (
        Index("ix_email_records_status_created", "status", "created_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<EmailRecord(id={self.id}, "
            f"gmail_msg={self.gmail_message_id}, "
            f"status={self.status})>"
        )
