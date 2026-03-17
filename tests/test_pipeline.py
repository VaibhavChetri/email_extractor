"""
Integration tests for the full pipeline.

Tests the complete flow: dummy email → text processing → prompt building → mock LLM → result.
Runs in DUMMY_MODE without external services.
"""

import os

import pytest

# Ensure dummy mode for tests
os.environ["DUMMY_MODE"] = "true"
os.environ["LLM_API_KEY"] = ""

from app.services.dummy_gmail import fetch_email, get_new_message_ids
from app.services.gmail_service import GmailService
from app.services.llm_service import build_xml_prompt, parse_llm_json, call_llm_sync
from app.services.pdf_service import extract_from_dummy
from app.utils.text_processing import (
    clean_pdf_text,
    clean_text,
    html_to_text,
    truncate_text,
    estimate_token_count,
    xml_escape,
)


class TestTextProcessing:
    """Test text processing utilities."""

    def test_html_to_text(self):
        html = "<html><body><p>Hello <b>World</b></p><script>bad</script></body></html>"
        result = html_to_text(html)
        assert "Hello" in result
        assert "World" in result
        assert "script" not in result
        assert "<" not in result

    def test_clean_text_whitespace(self):
        text = "  hello   world  \n\n\n\n\n  test  "
        result = clean_text(text)
        assert "hello world" in result
        # Should not have more than 1 consecutive blank line
        assert "\n\n\n" not in result

    def test_clean_pdf_text_ligatures(self):
        text = "The o\ufb03ce had a \ufb01re"
        result = clean_pdf_text(text)
        assert "office" in result
        assert "fire" in result

    def test_clean_pdf_text_page_numbers(self):
        text = "Real content\n- 1 -\nMore content\nPage 5 of 10\nFinal"
        result = clean_pdf_text(text)
        assert "Real content" in result
        assert "- 1 -" not in result
        assert "Page 5 of 10" not in result

    def test_truncate_text_preserves_sentences(self):
        # Create text long enough that truncation kicks in (must exceed max_chars)
        text = "First sentence. " * 20  # ~320 chars
        result = truncate_text(text, max_chars=200)
        assert "[TRUNCATED" in result
        assert len(result) <= 300  # text + notice

    def test_truncate_text_short(self):
        text = "Short text"
        assert truncate_text(text) == text

    def test_estimate_token_count(self):
        text = "a" * 400
        assert estimate_token_count(text) == 100

    def test_xml_escape(self):
        assert xml_escape("a & b") == "a &amp; b"
        assert xml_escape("a < b") == "a &lt; b"
        assert xml_escape('a "b" c') == "a &quot;b&quot; c"


class TestDummyGmail:
    """Test dummy Gmail service."""

    def test_get_message_ids(self):
        ids = get_new_message_ids()
        assert len(ids) >= 2
        assert "dummy_msg_001" in ids
        assert "dummy_msg_002" in ids

    def test_fetch_financial_email(self):
        email = fetch_email("dummy_msg_001")
        assert email is not None
        assert email["sender"] == "finance@example.com"
        assert "Q3" in email["subject"]
        assert email["has_pdf"] is True

    def test_fetch_contract_email(self):
        email = fetch_email("dummy_msg_002")
        assert email is not None
        assert email["sender"] == "legal@vendor.com"
        assert "Contract" in email["subject"]

    def test_fetch_nonexistent(self):
        email = fetch_email("nonexistent")
        assert email is None


class TestGmailService:
    """Test GmailService with dummy mode."""

    def test_service_returns_dummy_messages(self):
        service = GmailService()
        ids = service.get_new_messages()
        assert len(ids) >= 2

    def test_service_fetches_dummy_email(self):
        service = GmailService()
        email = service.fetch_email("dummy_msg_001")
        assert email is not None
        assert email["subject"] is not None


class TestFullPipeline:
    """Test the complete processing pipeline in dummy mode."""

    def test_pipeline_financial_email(self):
        """Full pipeline: fetch → extract → prompt → LLM → parse."""

        # Step 1: Fetch email
        email_data = fetch_email("dummy_msg_001")
        assert email_data is not None

        # Step 2: Extract PDF
        pdf_result = extract_from_dummy("dummy_msg_001")
        assert pdf_result.total_pages == 3
        assert len(pdf_result.full_text) > 100

        # Step 3: Build prompt
        prompt = build_xml_prompt(
            email_data=email_data,
            pdf_result=pdf_result,
        )
        assert "<context>" in prompt
        assert "<email>" in prompt
        assert "<attachments>" in prompt
        assert "<instruction>" in prompt
        assert len(prompt) > 500

        # Step 4: Call LLM (mock)
        response_text, usage, latency = call_llm_sync(prompt)
        assert len(response_text) > 100
        assert usage["input_tokens"] > 0
        assert latency > 0

        # Step 5: Parse response
        structured = parse_llm_json(response_text)
        assert structured is not None
        assert "summary" in structured
        assert "action_items" in structured
        assert "key_data_points" in structured

    def test_pipeline_contract_email(self):
        """Full pipeline for contract email."""

        email_data = fetch_email("dummy_msg_002")
        pdf_result = extract_from_dummy("dummy_msg_002")
        prompt = build_xml_prompt(
            email_data=email_data,
            pdf_result=pdf_result,
        )
        response_text, usage, latency = call_llm_sync(prompt)
        structured = parse_llm_json(response_text)

        assert structured is not None
        assert structured["document_type"] == "contract"
        assert "deadlines" in structured

    def test_pipeline_without_pdf(self):
        """Pipeline with email only (no PDF)."""

        email_data = {
            "sender": "test@example.com",
            "recipient": "me@example.com",
            "subject": "Quick question",
            "date": "2024-10-15",
            "body_text": "Can you send me the latest report?",
        }

        prompt = build_xml_prompt(email_data=email_data)
        assert "<email>" in prompt
        assert "<attachments>" not in prompt

        response_text, usage, latency = call_llm_sync(prompt)
        structured = parse_llm_json(response_text)
        assert structured is not None
