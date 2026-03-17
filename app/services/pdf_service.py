"""
PDF extraction engine.

Dual-engine strategy:
  - Primary: PyMuPDF (fitz) — fastest, handles 95%+ of PDFs
  - Fallback: pdfplumber — better for complex tables

Also provides extract_from_dummy() for dummy mode.
"""

import io
from dataclasses import dataclass, field
from typing import Optional

from app.core.config import get_settings
from app.core.logging_config import get_logger
from app.services.dummy_gmail import get_dummy_pdf_text
from app.utils.text_processing import clean_pdf_text

logger = get_logger(__name__)


@dataclass
class PDFExtractionResult:
    """
    Structured result from PDF text extraction.

    Contains per-page text and tables, plus aggregated full_text.
    Provides to_llm_text() for prompt building and to_dict() for storage.
    """

    filename: str
    total_pages: int
    pages: list[dict] = field(default_factory=list)
    full_text: str = ""
    metadata: dict = field(default_factory=dict)
    extraction_method: str = "pymupdf"
    errors: list[str] = field(default_factory=list)

    def to_llm_text(self) -> str:
        """
        Format extraction result for LLM consumption.

        Output:
            [Page 1]
            {page text}

            [Page 1 - Table 1]
            Col1 | Col2 | Col3
            val1 | val2 | val3

            [Page 2]
            {page text}
            ...
        """
        parts = []

        for page in self.pages:
            page_num = page.get("page_num", "?")
            text = page.get("text", "").strip()

            if text:
                parts.append(f"[Page {page_num}]")
                parts.append(text)
                parts.append("")  # blank line

            # Tables
            tables = page.get("tables", [])
            for idx, table in enumerate(tables, 1):
                if table:
                    parts.append(f"[Page {page_num} - Table {idx}]")
                    for row in table:
                        parts.append(" | ".join(str(cell) for cell in row))
                    parts.append("")

        return "\n".join(parts).strip()

    def to_dict(self) -> dict:
        """Serializable representation for database storage."""
        return {
            "filename": self.filename,
            "total_pages": self.total_pages,
            "extraction_method": self.extraction_method,
            "errors": self.errors,
            "page_count": len(self.pages),
            "text_length": len(self.full_text),
        }


# ============================================================
# Extraction from Real PDF Bytes
# ============================================================

def extract_from_bytes(
    pdf_bytes: bytes,
    filename: str = "document.pdf",
) -> PDFExtractionResult:
    """
    Extract text and tables from PDF bytes.

    Strategy:
    1. Try PyMuPDF (fast, reliable for most PDFs)
    2. If PyMuPDF returns no text, fall back to pdfplumber
    3. Clean extracted text per page
    """
    result = PDFExtractionResult(
        filename=filename,
        total_pages=0,
        extraction_method="pymupdf",
    )

    # --- Try PyMuPDF first ---
    try:
        result = _extract_pymupdf(pdf_bytes, filename)
        logger.info(
            "pdf_extracted_pymupdf",
            filename=filename,
            pages=result.total_pages,
            text_length=len(result.full_text),
        )

        # Check if we actually got text
        if result.full_text.strip():
            return result

        # PyMuPDF returned empty — try pdfplumber
        logger.warning(
            "pymupdf_empty_text_falling_back",
            filename=filename,
        )

    except Exception as e:
        logger.warning(
            "pymupdf_failed_falling_back",
            filename=filename,
            error=str(e),
        )
        result.errors.append(f"PyMuPDF failed: {str(e)}")

    # --- Fallback: pdfplumber ---
    try:
        result = _extract_pdfplumber(pdf_bytes, filename)
        result.errors = result.errors  # preserve any pymupdf errors
        logger.info(
            "pdf_extracted_pdfplumber",
            filename=filename,
            pages=result.total_pages,
            text_length=len(result.full_text),
        )
        return result

    except Exception as e:
        logger.error(
            "pdf_extraction_failed_both_engines",
            filename=filename,
            error=str(e),
        )
        result.errors.append(f"pdfplumber failed: {str(e)}")
        result.extraction_method = "failed"
        return result


def _extract_pymupdf(pdf_bytes: bytes, filename: str) -> PDFExtractionResult:
    """Extract using PyMuPDF (fitz)."""
    import fitz

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")

    pages = []
    all_text_parts = []

    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text("text")
        cleaned = clean_pdf_text(text) if text else ""

        page_data = {
            "page_num": page_num + 1,
            "text": cleaned,
            "tables": [],  # PyMuPDF basic mode doesn't extract tables
        }

        pages.append(page_data)
        if cleaned:
            all_text_parts.append(cleaned)

    doc.close()

    full_text = "\n\n".join(all_text_parts)

    return PDFExtractionResult(
        filename=filename,
        total_pages=len(pages),
        pages=pages,
        full_text=full_text,
        extraction_method="pymupdf",
        metadata={"engine": "PyMuPDF", "version": fitz.version[0]},
    )


def _extract_pdfplumber(pdf_bytes: bytes, filename: str) -> PDFExtractionResult:
    """Extract using pdfplumber (better table support)."""
    import pdfplumber

    pages = []
    all_text_parts = []

    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page_num, page in enumerate(pdf.pages, 1):
            # Extract text
            text = page.extract_text() or ""
            cleaned = clean_pdf_text(text) if text else ""

            # Extract tables
            tables = []
            try:
                raw_tables = page.extract_tables()
                for table in raw_tables:
                    if table:
                        # Clean None values
                        cleaned_table = [
                            [str(cell) if cell else "" for cell in row]
                            for row in table
                        ]
                        tables.append(cleaned_table)
            except Exception as e:
                logger.warning(
                    "table_extraction_failed",
                    page=page_num,
                    error=str(e),
                )

            page_data = {
                "page_num": page_num,
                "text": cleaned,
                "tables": tables,
            }

            pages.append(page_data)
            if cleaned:
                all_text_parts.append(cleaned)

    full_text = "\n\n".join(all_text_parts)

    return PDFExtractionResult(
        filename=filename,
        total_pages=len(pages),
        pages=pages,
        full_text=full_text,
        extraction_method="pdfplumber",
        metadata={"engine": "pdfplumber"},
    )


# ============================================================
# Dummy Mode Extraction
# ============================================================

def extract_from_dummy(message_id: str) -> PDFExtractionResult:
    """
    Build a PDFExtractionResult from dummy email data.
    Used when DUMMY_MODE=true and no real PDF bytes exist.
    """
    dummy_data = get_dummy_pdf_text(message_id)

    if not dummy_data:
        logger.warning("no_dummy_pdf_data", message_id=message_id)
        return PDFExtractionResult(
            filename="no_pdf.pdf",
            total_pages=0,
            extraction_method="dummy",
            errors=["No dummy PDF data for this message"],
        )

    pages = dummy_data.get("pages", [])
    all_text_parts = []

    for page in pages:
        text = page.get("text", "")
        if text:
            all_text_parts.append(text)

    full_text = "\n\n".join(all_text_parts)

    return PDFExtractionResult(
        filename=f"dummy_{message_id}.pdf",
        total_pages=len(pages),
        pages=pages,
        full_text=full_text,
        extraction_method="dummy",
        metadata={"engine": "dummy", "message_id": message_id},
    )
