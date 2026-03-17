"""
Text processing utilities for the pipeline.

Functions for cleaning, normalizing, and preparing text
from emails and PDFs for LLM consumption.
"""

import re
import html as html_module
from typing import Optional

from bs4 import BeautifulSoup


# ============================================================
# HTML → Plain Text
# ============================================================

def html_to_text(html_content: str) -> str:
    """
    Convert HTML email body to clean plain text.

    - Removes script/style elements entirely
    - Block elements (div, p, br, h1-h6, li) → newlines
    - Strips all remaining tags
    - Decodes HTML entities
    """
    if not html_content:
        return ""

    soup = BeautifulSoup(html_content, "lxml")

    # Remove script and style elements
    for element in soup(["script", "style", "head", "meta", "link"]):
        element.decompose()

    # Insert newlines for block elements
    block_tags = [
        "div", "p", "br", "h1", "h2", "h3", "h4", "h5", "h6",
        "li", "tr", "blockquote", "pre", "hr", "section", "article",
    ]
    for tag in soup.find_all(block_tags):
        tag.insert_before("\n")
        tag.insert_after("\n")

    # Get text
    text = soup.get_text(separator=" ")

    # Decode HTML entities
    text = html_module.unescape(text)

    return clean_text(text)


# ============================================================
# General Text Cleaning
# ============================================================

def clean_text(text: str) -> str:
    """
    Clean and normalize text.

    - Remove invisible/control characters (keep newlines and tabs)
    - Collapse multiple spaces into one
    - Collapse 3+ newlines into 2
    - Strip each line
    - Strip leading/trailing whitespace
    """
    if not text:
        return ""

    # Remove invisible characters (zero-width, soft hyphens, etc.)
    text = re.sub(r'[\u200b\u200c\u200d\u2060\ufeff\u00ad]', '', text)

    # Remove other control characters except \n, \r, \t
    text = re.sub(r'[^\S\n\r\t ]+', '', text)

    # Collapse multiple spaces (not newlines) into single space
    text = re.sub(r'[^\S\n]+', ' ', text)

    # Strip each line
    lines = [line.strip() for line in text.splitlines()]

    # Remove excessive blank lines (keep max 1 blank line between content)
    cleaned_lines = []
    blank_count = 0
    for line in lines:
        if not line:
            blank_count += 1
            if blank_count <= 1:
                cleaned_lines.append(line)
        else:
            blank_count = 0
            cleaned_lines.append(line)

    return "\n".join(cleaned_lines).strip()


# ============================================================
# PDF-Specific Text Cleaning
# ============================================================

# Common ligature replacements
_LIGATURE_MAP = {
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\ufb00": "ff",
    "\ufb06": "st",
    "\ufb05": "st",
}

# Common page number patterns
_PAGE_NUMBER_PATTERNS = [
    r'^\s*-?\s*\d+\s*-?\s*$',                    # "- 1 -" or "1"
    r'^\s*page\s+\d+\s*(of\s+\d+)?\s*$',        # "Page 1" or "Page 1 of 10"
    r'^\s*\d+\s*/\s*\d+\s*$',                     # "1/10"
]


def clean_pdf_text(text: str) -> str:
    """
    Clean PDF-extracted text.

    - Fix common ligature characters
    - Rejoin broken hyphenated words (line-ending hyphens)
    - Remove standalone page numbers
    - General text cleaning
    """
    if not text:
        return ""

    # Fix ligatures
    for ligature, replacement in _LIGATURE_MAP.items():
        text = text.replace(ligature, replacement)

    # Fix broken hyphens at line ends: "some-\nword" → "someword"
    text = re.sub(r'(\w)-\s*\n\s*(\w)', r'\1\2', text)

    # Remove standalone page numbers
    lines = text.splitlines()
    cleaned_lines = []
    for line in lines:
        is_page_number = any(
            re.match(pattern, line, re.IGNORECASE)
            for pattern in _PAGE_NUMBER_PATTERNS
        )
        if not is_page_number:
            cleaned_lines.append(line)

    text = "\n".join(cleaned_lines)

    return clean_text(text)


# ============================================================
# Text Truncation
# ============================================================

def truncate_text(text: str, max_chars: int = 50000) -> str:
    """
    Truncate text to max_chars while preserving sentence boundaries.

    Adds a [TRUNCATED] notice if text was cut.
    Tries to break at sentence end (. ! ?) to avoid mid-sentence cuts.
    """
    if not text or len(text) <= max_chars:
        return text

    # Reserve space for truncation notice
    notice = "\n\n[TRUNCATED: Content exceeded maximum length. " \
             f"Showing first {max_chars:,} characters.]"
    effective_max = max_chars - len(notice)

    if effective_max <= 0:
        return text[:max_chars]

    # Try to find last sentence boundary before the limit
    truncated = text[:effective_max]

    # Look for sentence-ending punctuation in last 500 chars
    search_region = truncated[-500:] if len(truncated) > 500 else truncated
    last_sentence_end = -1

    for match in re.finditer(r'[.!?]\s', search_region):
        last_sentence_end = match.end()

    if last_sentence_end > 0:
        # Cut at sentence boundary
        cut_point = len(truncated) - len(search_region) + last_sentence_end
        truncated = truncated[:cut_point].rstrip()
    else:
        # No sentence boundary found — cut at last word boundary
        last_space = truncated.rfind(' ')
        if last_space > effective_max - 200:
            truncated = truncated[:last_space].rstrip()

    return truncated + notice


# ============================================================
# Token Estimation
# ============================================================

def estimate_token_count(text: str) -> int:
    """
    Rough token estimate at ~4 characters per token.

    This is a fast approximation. For exact counts, use tiktoken.
    Works well enough for budget estimation and truncation decisions.
    """
    if not text:
        return 0
    return max(1, len(text) // 4)


# ============================================================
# XML Escaping
# ============================================================

def xml_escape(text: str) -> str:
    """
    Escape special characters for safe XML embedding.

    Handles: & < > " '
    Order matters: & must be first to avoid double-escaping.
    """
    if not text:
        return ""

    text = text.replace("&", "&amp;")
    text = text.replace("<", "&lt;")
    text = text.replace(">", "&gt;")
    text = text.replace('"', "&quot;")
    text = text.replace("'", "&apos;")

    return text
