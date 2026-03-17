"""
Tests for LLM service.

Tests XML prompt building, XML escaping, JSON parsing edge cases, and mock responses.
"""

import json

import pytest

from app.services.llm_service import (
    build_xml_prompt,
    parse_llm_json,
    _get_mock_response,
    SYSTEM_PROMPT,
    DEFAULT_INSTRUCTION,
)
from app.services.pdf_service import PDFExtractionResult


class TestBuildXMLPrompt:
    """Test XML prompt builder."""

    def test_basic_email_prompt(self):
        email_data = {
            "sender": "test@example.com",
            "recipient": "user@example.com",
            "subject": "Test Subject",
            "date": "2024-10-15",
            "body_text": "Hello, this is a test email.",
        }

        prompt = build_xml_prompt(email_data=email_data)

        assert "<context>" in prompt
        assert "<email>" in prompt
        assert "<from>test@example.com</from>" in prompt
        assert "<subject>Test Subject</subject>" in prompt
        assert "<body>Hello, this is a test email.</body>" in prompt
        assert "<instruction>" in prompt
        assert "</context>" in prompt

    def test_prompt_with_pdf(self):
        pdf_result = PDFExtractionResult(
            filename="test.pdf",
            total_pages=1,
            pages=[{"page_num": 1, "text": "PDF content here", "tables": []}],
            full_text="PDF content here",
            extraction_method="pymupdf",
        )

        prompt = build_xml_prompt(pdf_result=pdf_result)

        assert "<attachments>" in prompt
        assert '<pdf filename="test.pdf"' in prompt
        assert '<page number="1">' in prompt
        assert "PDF content here" in prompt

    def test_prompt_with_custom_instruction(self):
        prompt = build_xml_prompt(
            email_data={"sender": "a@b.com", "recipient": "", "subject": "", "date": "", "body_text": ""},
            custom_instruction="Summarize in 3 bullets",
        )

        assert "Summarize in 3 bullets" in prompt

    def test_xml_escaping_in_prompt(self):
        email_data = {
            "sender": "a&b<c>d@example.com",
            "recipient": "",
            "subject": "Test <HTML> & Special \"Chars\"",
            "date": "",
            "body_text": "Revenue > $1M & costs < $500K",
        }

        prompt = build_xml_prompt(email_data=email_data)

        assert "&amp;" in prompt
        assert "&lt;" in prompt
        assert "&gt;" in prompt

    def test_prompt_with_tables(self):
        pdf_result = PDFExtractionResult(
            filename="report.pdf",
            total_pages=1,
            pages=[{
                "page_num": 1,
                "text": "Summary",
                "tables": [
                    [["Name", "Value"], ["Revenue", "$42M"]],
                ],
            }],
            full_text="Summary",
        )

        prompt = build_xml_prompt(pdf_result=pdf_result)

        assert '<table page="1" index="1">' in prompt


class TestParseLLMJson:
    """Test JSON response parser."""

    def test_clean_json(self):
        text = '{"summary": "test", "confidence_score": 0.9}'
        result = parse_llm_json(text)
        assert result is not None
        assert result["summary"] == "test"

    def test_json_with_markdown_fences(self):
        text = '```json\n{"summary": "test"}\n```'
        result = parse_llm_json(text)
        assert result is not None
        assert result["summary"] == "test"

    def test_json_with_preamble(self):
        text = 'Here is the analysis:\n{"summary": "test", "score": 0.8}'
        result = parse_llm_json(text)
        assert result is not None
        assert result["summary"] == "test"

    def test_json_with_trailing_text(self):
        text = '{"summary": "test"}\n\nLet me know if you need more details.'
        result = parse_llm_json(text)
        assert result is not None
        assert result["summary"] == "test"

    def test_invalid_json(self):
        text = "This is not JSON at all."
        result = parse_llm_json(text)
        assert result is None

    def test_empty_input(self):
        assert parse_llm_json("") is None
        assert parse_llm_json(None) is None

    def test_nested_json(self):
        text = json.dumps({
            "summary": "test",
            "data": {"nested": True, "items": [1, 2, 3]},
        })
        result = parse_llm_json(text)
        assert result is not None
        assert result["data"]["nested"] is True


class TestMockResponse:
    """Test mock LLM response generation."""

    def test_financial_mock(self):
        text, usage, latency = _get_mock_response("Q3 Financial Report revenue analysis")
        parsed = json.loads(text)
        assert "summary" in parsed
        assert "42.3M" in parsed["summary"]
        assert usage["input_tokens"] > 0
        assert latency > 0

    def test_contract_mock(self):
        text, usage, latency = _get_mock_response("Contract License Agreement renewal")
        parsed = json.loads(text)
        assert parsed["document_type"] == "contract"

    def test_generic_mock(self):
        text, usage, latency = _get_mock_response("some random content")
        parsed = json.loads(text)
        assert "summary" in parsed


class TestConstants:
    """Test that key constants are defined."""

    def test_system_prompt_exists(self):
        assert len(SYSTEM_PROMPT) > 100
        assert "precise" in SYSTEM_PROMPT.lower()

    def test_default_instruction_exists(self):
        assert len(DEFAULT_INSTRUCTION) > 50
        assert "JSON" in DEFAULT_INSTRUCTION
