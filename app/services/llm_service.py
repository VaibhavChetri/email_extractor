"""
LLM service for DeepSeek / OpenAI-compatible API.

Responsibilities:
1. Build XML-structured prompts from email + PDF data
2. Send to LLM API (DeepSeek via OpenAI SDK)
3. Parse JSON responses (handles code fences, preamble, etc.)
4. Mock mode when no API key is configured

The XML structure ensures the LLM treats email and PDF content
as semantically separate, preventing cross-contamination.
"""

import json
import re
import time
from typing import Any, Optional

from app.core.config import get_settings
from app.core.logging_config import get_logger
from app.services.pdf_service import PDFExtractionResult
from app.utils.text_processing import xml_escape, truncate_text, estimate_token_count

logger = get_logger(__name__)


# ============================================================
# System Prompt
# ============================================================

SYSTEM_PROMPT = (
    "You are a precise document analysis assistant. You receive email content "
    "and attached PDF documents. Your task is to:\n"
    "1) Carefully read and understand both the email body and any attached PDF content.\n"
    "2) Identify key information, data points, action items, and critical details.\n"
    "3) Provide a structured analysis based on the instruction given.\n\n"
    "Rules:\n"
    "- Be precise and factual.\n"
    "- Only reference information present in the provided documents.\n"
    "- When citing numbers or data, include the exact figures.\n"
    "- If information is ambiguous or missing, explicitly state that.\n"
    "- Structure your response as valid JSON when requested.\n"
    "- Reference page numbers when citing PDF content."
)

DEFAULT_INSTRUCTION = (
    "Analyze the provided email and any attached documents. "
    "Return your analysis as a JSON object with the following structure:\n"
    "{\n"
    '  "summary": "2-3 sentence summary of the email and attachments",\n'
    '  "sender_intent": "What does the sender want?",\n'
    '  "key_data_points": ["important numbers, dates, facts"],\n'
    '  "action_items": ["required actions"],\n'
    '  "deadlines": ["time-sensitive items"],\n'
    '  "risks_or_concerns": ["red flags or issues"],\n'
    '  "questions_to_address": ["explicit questions from the sender"],\n'
    '  "document_type": "report|contract|invoice|proposal|other",\n'
    '  "confidence_score": 0.95\n'
    "}\n\n"
    "Respond with ONLY the JSON object, no additional text."
)


# ============================================================
# XML Prompt Builder
# ============================================================

def build_xml_prompt(
    email_data: Optional[dict] = None,
    pdf_result: Optional[PDFExtractionResult] = None,
    custom_instruction: Optional[str] = None,
) -> str:
    """
    Build an XML-structured prompt for the LLM.

    Structure:
        <context>
          <email>
            <from>...</from>
            <to>...</to>
            <subject>...</subject>
            <date>...</date>
            <body>...</body>
          </email>
          <attachments>
            <pdf filename="..." pages="..." extraction_method="...">
              <page number="1">...</page>
              <table page="1" index="1">Col|Col\nVal|Val</table>
            </pdf>
          </attachments>
        </context>
        <instruction>...</instruction>
    """
    settings = get_settings()
    parts = ["<context>"]

    # --- Email Section ---
    if email_data:
        parts.append("  <email>")
        parts.append(f"    <from>{xml_escape(email_data.get('sender', ''))}</from>")
        parts.append(f"    <to>{xml_escape(email_data.get('recipient', ''))}</to>")
        parts.append(f"    <subject>{xml_escape(email_data.get('subject', ''))}</subject>")
        parts.append(f"    <date>{xml_escape(email_data.get('date', ''))}</date>")

        body = email_data.get("body_text", "") or ""
        body = truncate_text(body, settings.max_text_chars)
        parts.append(f"    <body>{xml_escape(body)}</body>")

        parts.append("  </email>")

    # --- Attachments Section ---
    if pdf_result and pdf_result.pages:
        parts.append("  <attachments>")
        parts.append(
            f'    <pdf filename="{xml_escape(pdf_result.filename)}" '
            f'pages="{pdf_result.total_pages}" '
            f'extraction_method="{pdf_result.extraction_method}">'
        )

        for page in pdf_result.pages:
            page_num = page.get("page_num", "?")
            text = page.get("text", "").strip()

            if text:
                text = truncate_text(text, settings.max_text_chars)
                parts.append(
                    f'      <page number="{page_num}">{xml_escape(text)}</page>'
                )

            # Tables
            for idx, table in enumerate(page.get("tables", []), 1):
                if table:
                    table_str = "\n".join(
                        " | ".join(str(cell) for cell in row)
                        for row in table
                    )
                    parts.append(
                        f'      <table page="{page_num}" index="{idx}">'
                        f"{xml_escape(table_str)}</table>"
                    )

        parts.append("    </pdf>")
        parts.append("  </attachments>")

    parts.append("</context>")

    # --- Instruction ---
    instruction = custom_instruction or DEFAULT_INSTRUCTION
    parts.append("")
    parts.append(f"<instruction>{xml_escape(instruction)}</instruction>")

    prompt = "\n".join(parts)

    logger.info(
        "xml_prompt_built",
        prompt_length=len(prompt),
        estimated_tokens=estimate_token_count(prompt),
        has_email=email_data is not None,
        has_pdf=pdf_result is not None,
    )

    return prompt


# ============================================================
# LLM API Call
# ============================================================

async def call_llm(
    prompt: str,
    system_prompt: str = SYSTEM_PROMPT,
) -> tuple[str, dict, float]:
    """
    Send prompt to LLM and return response.

    Returns:
        (response_text, usage_dict, latency_seconds)

    If no API key is configured, returns a mock response.
    """
    settings = get_settings()

    if not settings.has_llm_key:
        logger.info("llm_mock_mode_no_api_key")
        return _get_mock_response(prompt)

    try:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
        )

        start_time = time.time()

        response = await client.chat.completions.create(
            model=settings.llm_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            max_tokens=settings.llm_max_tokens,
            temperature=settings.llm_temperature,
        )

        latency = time.time() - start_time

        response_text = response.choices[0].message.content or ""
        usage = {
            "input_tokens": response.usage.prompt_tokens if response.usage else 0,
            "output_tokens": response.usage.completion_tokens if response.usage else 0,
            "total_tokens": response.usage.total_tokens if response.usage else 0,
        }

        logger.info(
            "llm_call_completed",
            model=settings.llm_model,
            latency_seconds=round(latency, 2),
            input_tokens=usage["input_tokens"],
            output_tokens=usage["output_tokens"],
        )

        return response_text, usage, latency

    except Exception as e:
        logger.error("llm_call_failed", error=str(e), model=settings.llm_model)
        raise


def call_llm_sync(
    prompt: str,
    system_prompt: str = SYSTEM_PROMPT,
) -> tuple[str, dict, float]:
    """
    Synchronous version of call_llm for Celery workers.

    Returns:
        (response_text, usage_dict, latency_seconds)
    """
    settings = get_settings()

    if not settings.has_llm_key:
        logger.info("llm_mock_mode_no_api_key_sync")
        return _get_mock_response(prompt)

    try:
        from openai import OpenAI

        client = OpenAI(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
        )

        start_time = time.time()

        response = client.chat.completions.create(
            model=settings.llm_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            max_tokens=settings.llm_max_tokens,
            temperature=settings.llm_temperature,
        )

        latency = time.time() - start_time

        response_text = response.choices[0].message.content or ""
        usage = {
            "input_tokens": response.usage.prompt_tokens if response.usage else 0,
            "output_tokens": response.usage.completion_tokens if response.usage else 0,
            "total_tokens": response.usage.total_tokens if response.usage else 0,
        }

        logger.info(
            "llm_call_completed_sync",
            model=settings.llm_model,
            latency_seconds=round(latency, 2),
            input_tokens=usage["input_tokens"],
            output_tokens=usage["output_tokens"],
        )

        return response_text, usage, latency

    except Exception as e:
        logger.error("llm_call_failed_sync", error=str(e), model=settings.llm_model)
        raise


# ============================================================
# JSON Response Parser
# ============================================================

def parse_llm_json(text: str) -> Optional[dict]:
    """
    Parse JSON from LLM response text.

    Handles common edge cases:
    1. Clean JSON
    2. Markdown code fences (```json ... ```)
    3. Conversational preamble before JSON
    4. Trailing text after closing brace

    Returns parsed dict, or None if parsing fails.
    """
    if not text:
        return None

    text = text.strip()

    # Strategy 1: Direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Strategy 2: Strip markdown code fences
    fence_pattern = r'```(?:json)?\s*\n?(.*?)\n?\s*```'
    fence_match = re.search(fence_pattern, text, re.DOTALL)
    if fence_match:
        try:
            return json.loads(fence_match.group(1).strip())
        except json.JSONDecodeError:
            pass

    # Strategy 3: Find first { and last } — parse that substring
    first_brace = text.find("{")
    last_brace = text.rfind("}")

    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        candidate = text[first_brace : last_brace + 1]
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass

    # Strategy 4: Try to find a JSON array
    first_bracket = text.find("[")
    last_bracket = text.rfind("]")

    if first_bracket != -1 and last_bracket != -1 and last_bracket > first_bracket:
        candidate = text[first_bracket : last_bracket + 1]
        try:
            parsed = json.loads(candidate)
            return {"data": parsed}  # wrap array in dict
        except json.JSONDecodeError:
            pass

    logger.warning(
        "json_parse_failed",
        text_preview=text[:200],
        text_length=len(text),
    )
    return None


# ============================================================
# Mock Response
# ============================================================

def _get_mock_response(prompt: str) -> tuple[str, dict, float]:
    """
    Generate a realistic mock LLM response.
    Used when LLM_API_KEY is empty.
    """
    # Determine if this looks like financial or contract content
    prompt_lower = prompt.lower()

    if "financial" in prompt_lower or "revenue" in prompt_lower or "q3" in prompt_lower:
        mock_output = {
            "summary": (
                "Q3 2024 Financial Report showing record revenue of $42.3M "
                "(+15% YoY) with improved gross margin at 68.2%. "
                "APAC region leads growth at 23.6%."
            ),
            "sender_intent": (
                "VP Finance seeking executive review and decisions on "
                "APAC budget increase, R&D allocation, and rising CAC."
            ),
            "key_data_points": [
                "Total Revenue: $42.3M (+15% YoY)",
                "Gross Margin: 68.2% (up from 65.4%)",
                "Net Income: $8.7M (12% above forecast)",
                "APAC Growth: 23.6% YoY",
                "Customer Count: 1,247 (net add +89)",
                "ARR: $168.4M",
                "CAC: $156",
                "Churn Rate: 2.1% (down from 2.8%)",
            ],
            "action_items": [
                "Decide on APAC marketing budget increase (current $2.8M → proposed $3.9M)",
                "Approve R&D allocation for Q4 ($4.2M)",
                "Address rising Customer Acquisition Cost ($156)",
                "Respond by October 20th",
            ],
            "deadlines": [
                "October 20, 2024 — Response deadline for Q3 report review",
            ],
            "risks_or_concerns": [
                "Customer Acquisition Cost rising to $156 — needs evaluation",
                "R&D spend at $4.2M requires approval",
                "APAC expansion increasing headcount (45 → 67) adds fixed costs",
            ],
            "questions_to_address": [
                "Should APAC marketing budget increase given 23% growth?",
                "Proceed with Q4 R&D allocation at $4.2M?",
                "Is $156 CAC acceptable?",
            ],
            "document_type": "report",
            "confidence_score": 0.95,
        }
    elif "contract" in prompt_lower or "license" in prompt_lower or "agreement" in prompt_lower:
        mock_output = {
            "summary": (
                "Enterprise License Agreement renewal for 3-year term "
                "(2025-2027) with TechVendor Solutions. Annual fee starting "
                "at $275,000 with 3% annual escalation. Includes 99.95% SLA "
                "and Premium 24/7 support."
            ),
            "sender_intent": (
                "Enterprise Sales Director seeking contract renewal decision "
                "before November 15, 2024 to ensure service continuity."
            ),
            "key_data_points": [
                "Contract Term: 3 years (Jan 2025 - Dec 2027)",
                "Year 1 Fee: $275,000",
                "Year 2 Fee: $283,250",
                "Year 3 Fee: $291,748",
                "Total 3-year cost: $849,998",
                "SLA Uptime: 99.95%",
                "SLA Credit: 5% per 0.1% below target (max 30%)",
                "Support: Premium 24/7, P1 response in 1 hour",
                "Users: Up to 5,000 named users",
                "Data Centers: US-East (primary), US-West (DR)",
            ],
            "action_items": [
                "Legal team review of full contract terms",
                "Evaluate 3% annual fee increase vs. market rates",
                "Verify SLA terms meet current requirements",
                "Confirm data residency compliance",
                "Respond by November 15, 2024",
            ],
            "deadlines": [
                "November 15, 2024 — Response deadline",
                "December 31, 2024 — Current contract expiration",
                "January 15, 2025 — Year 1 payment due",
            ],
            "risks_or_concerns": [
                "3% annual escalation compounds to ~6.1% over 3 years",
                "Late payment penalty at 1.5% per month is aggressive",
                "90-day termination notice required",
                "Data retention extends 90 days past contract end",
            ],
            "questions_to_address": [],
            "document_type": "contract",
            "confidence_score": 0.93,
        }
    else:
        mock_output = {
            "summary": "Document analysis completed. Content has been reviewed.",
            "sender_intent": "Information sharing and review request.",
            "key_data_points": ["Content analyzed from provided documents"],
            "action_items": ["Review the detailed analysis"],
            "deadlines": [],
            "risks_or_concerns": [],
            "questions_to_address": [],
            "document_type": "other",
            "confidence_score": 0.80,
        }

    mock_text = json.dumps(mock_output, indent=2)
    mock_usage = {
        "input_tokens": estimate_token_count(prompt),
        "output_tokens": estimate_token_count(mock_text),
        "total_tokens": estimate_token_count(prompt) + estimate_token_count(mock_text),
    }
    mock_latency = 0.42  # simulated

    logger.info(
        "mock_llm_response_generated",
        input_tokens=mock_usage["input_tokens"],
        output_tokens=mock_usage["output_tokens"],
    )

    return mock_text, mock_usage, mock_latency
