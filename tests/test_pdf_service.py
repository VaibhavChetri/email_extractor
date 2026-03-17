"""
Tests for PDF extraction service.

Tests dummy extraction, to_llm_text() formatting, and to_dict() serialization.
"""

import pytest

from app.services.pdf_service import (
    PDFExtractionResult,
    extract_from_dummy,
)


class TestPDFExtractionResult:
    """Test PDFExtractionResult dataclass."""

    def test_to_llm_text_with_pages(self):
        result = PDFExtractionResult(
            filename="test.pdf",
            total_pages=2,
            pages=[
                {"page_num": 1, "text": "Page one content", "tables": []},
                {"page_num": 2, "text": "Page two content", "tables": []},
            ],
            full_text="Page one content\n\nPage two content",
        )

        llm_text = result.to_llm_text()
        assert "[Page 1]" in llm_text
        assert "Page one content" in llm_text
        assert "[Page 2]" in llm_text
        assert "Page two content" in llm_text

    def test_to_llm_text_with_tables(self):
        result = PDFExtractionResult(
            filename="test.pdf",
            total_pages=1,
            pages=[
                {
                    "page_num": 1,
                    "text": "Some text",
                    "tables": [
                        [
                            ["Name", "Value"],
                            ["Revenue", "$42M"],
                        ]
                    ],
                }
            ],
            full_text="Some text",
        )

        llm_text = result.to_llm_text()
        assert "[Page 1 - Table 1]" in llm_text
        assert "Name | Value" in llm_text
        assert "Revenue | $42M" in llm_text

    def test_to_dict(self):
        result = PDFExtractionResult(
            filename="report.pdf",
            total_pages=3,
            pages=[{"page_num": 1, "text": "text", "tables": []}],
            full_text="text",
            extraction_method="pymupdf",
            errors=["minor warning"],
        )

        d = result.to_dict()
        assert d["filename"] == "report.pdf"
        assert d["total_pages"] == 3
        assert d["extraction_method"] == "pymupdf"
        assert d["errors"] == ["minor warning"]
        assert d["page_count"] == 1
        assert d["text_length"] == 4

    def test_empty_result(self):
        result = PDFExtractionResult(
            filename="empty.pdf",
            total_pages=0,
        )

        assert result.to_llm_text() == ""
        assert result.to_dict()["total_pages"] == 0


class TestExtractFromDummy:
    """Test dummy PDF extraction."""

    def test_extract_financial_report(self):
        result = extract_from_dummy("dummy_msg_001")

        assert result.filename == "dummy_dummy_msg_001.pdf"
        assert result.total_pages == 3
        assert result.extraction_method == "dummy"
        assert "Revenue" in result.full_text or "revenue" in result.full_text
        assert len(result.pages) == 3

    def test_extract_contract(self):
        result = extract_from_dummy("dummy_msg_002")

        assert result.total_pages == 3
        assert result.extraction_method == "dummy"
        assert "License" in result.full_text or "license" in result.full_text

    def test_extract_unknown_message(self):
        result = extract_from_dummy("nonexistent_msg")

        assert result.total_pages == 0
        assert len(result.errors) > 0

    def test_llm_text_has_page_markers(self):
        result = extract_from_dummy("dummy_msg_001")
        llm_text = result.to_llm_text()

        assert "[Page 1]" in llm_text
        assert "[Page 2]" in llm_text
        assert "[Page 3]" in llm_text
