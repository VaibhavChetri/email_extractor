"""
Dummy Gmail service for development and testing.

Provides 2 pre-defined dummy emails with realistic content:
1. Financial Report (Q3 numbers, revenue tables, APAC analysis)
2. Contract Renewal (enterprise license, SLA, support terms)

Used when DUMMY_MODE=true — no Gmail API credentials needed.
"""

from datetime import datetime, timezone
from typing import Optional


# ============================================================
# Dummy Email Data
# ============================================================

DUMMY_EMAILS = {
    "dummy_msg_001": {
        "id": "dummy_msg_001",
        "threadId": "dummy_thread_001",
        "historyId": "12345",
        "sender": "finance@example.com",
        "recipient": "ceo@example.com",
        "subject": "Q3 Financial Report - Action Required",
        "date": datetime(2024, 10, 15, 9, 30, 0, tzinfo=timezone.utc).isoformat(),
        "body_text": (
            "Hi Team,\n\n"
            "Please find attached the Q3 2024 Financial Report for your review.\n\n"
            "Key Highlights:\n"
            "- Total Revenue: $42.3M (up 15% YoY)\n"
            "- Gross Margin: 68.2% (up from 65.4% in Q2)\n"
            "- Operating Expenses: $28.1M (within budget)\n"
            "- Net Income: $8.7M (exceeding forecast by 12%)\n\n"
            "Critical Questions Requiring Your Input:\n"
            "1. Should we increase the APAC marketing budget given the 23% growth?\n"
            "2. The R&D allocation for Q4 is currently at $4.2M — do we proceed?\n"
            "3. Customer acquisition cost has risen to $156 — is this acceptable?\n\n"
            "Please review the full report and respond by October 20th.\n\n"
            "Best regards,\n"
            "Sarah Chen\n"
            "VP Finance"
        ),
        "body_html": None,
        "has_pdf": True,
        "pdf_attachment": {
            "filename": "Q3_2024_Financial_Report.pdf",
            "attachment_id": "dummy_attach_001",
            "size": 245760,
        },
    },
    "dummy_msg_002": {
        "id": "dummy_msg_002",
        "threadId": "dummy_thread_002",
        "historyId": "12346",
        "sender": "legal@vendor.com",
        "recipient": "procurement@example.com",
        "subject": "Contract Renewal - Enterprise License Agreement",
        "date": datetime(2024, 10, 16, 14, 15, 0, tzinfo=timezone.utc).isoformat(),
        "body_text": (
            "Dear Procurement Team,\n\n"
            "We are reaching out regarding the renewal of your Enterprise License "
            "Agreement (ELA) which expires on December 31, 2024.\n\n"
            "Renewal Summary:\n"
            "- Annual License Fee: $275,000 (3% increase from current term)\n"
            "- Contract Term: 3 years (January 1, 2025 - December 31, 2027)\n"
            "- SLA Uptime Guarantee: 99.95%\n"
            "- Support Tier: Premium 24/7 with 1-hour response time\n\n"
            "Please find the full contract attached for your legal team's review. "
            "We would appreciate a response by November 15, 2024 to ensure "
            "uninterrupted service.\n\n"
            "Best regards,\n"
            "Michael Torres\n"
            "Enterprise Sales Director\n"
            "TechVendor Solutions Inc."
        ),
        "body_html": None,
        "has_pdf": True,
        "pdf_attachment": {
            "filename": "Enterprise_License_Agreement_2025.pdf",
            "attachment_id": "dummy_attach_002",
            "size": 189440,
        },
    },
}


# ============================================================
# Dummy PDF Text Content
# ============================================================

DUMMY_PDF_TEXTS = {
    "dummy_msg_001": {
        "pages": [
            {
                "page_num": 1,
                "text": (
                    "Q3 2024 FINANCIAL REPORT\n"
                    "Confidential — For Internal Distribution Only\n\n"
                    "EXECUTIVE SUMMARY\n\n"
                    "This report presents the financial results for Q3 2024 "
                    "(July 1 - September 30, 2024). The company achieved "
                    "record revenue of $42.3 million, representing a 15% "
                    "year-over-year increase. Gross margin improved to 68.2%, "
                    "driven by operational efficiencies and favorable product "
                    "mix shifts.\n\n"
                    "REVENUE BY REGION\n\n"
                    "Region | Q3 2024 | Q3 2023 | YoY Growth\n"
                    "North America | $22.1M | $19.8M | +11.6%\n"
                    "Europe | $11.4M | $10.2M | +11.8%\n"
                    "APAC | $6.8M | $5.5M | +23.6%\n"
                    "Rest of World | $2.0M | $1.3M | +53.8%\n"
                    "Total | $42.3M | $36.8M | +14.9%\n"
                ),
                "tables": [
                    [
                        ["Region", "Q3 2024", "Q3 2023", "YoY Growth"],
                        ["North America", "$22.1M", "$19.8M", "+11.6%"],
                        ["Europe", "$11.4M", "$10.2M", "+11.8%"],
                        ["APAC", "$6.8M", "$5.5M", "+23.6%"],
                        ["Rest of World", "$2.0M", "$1.3M", "+53.8%"],
                        ["Total", "$42.3M", "$36.8M", "+14.9%"],
                    ]
                ],
            },
            {
                "page_num": 2,
                "text": (
                    "REVENUE BY PRODUCT LINE\n\n"
                    "Product | Q3 2024 | % of Total\n"
                    "Enterprise Platform | $24.8M | 58.6%\n"
                    "Cloud Services | $11.2M | 26.5%\n"
                    "Professional Services | $4.1M | 9.7%\n"
                    "Support & Maintenance | $2.2M | 5.2%\n\n"
                    "KEY METRICS\n\n"
                    "- Customer Count: 1,247 (net add: +89)\n"
                    "- Net Revenue Retention: 118%\n"
                    "- Customer Acquisition Cost (CAC): $156\n"
                    "- Lifetime Value (LTV): $48,200\n"
                    "- LTV/CAC Ratio: 309x\n"
                    "- Annual Recurring Revenue (ARR): $168.4M\n"
                    "- Churn Rate: 2.1% (down from 2.8%)\n"
                ),
                "tables": [
                    [
                        ["Product", "Q3 2024", "% of Total"],
                        ["Enterprise Platform", "$24.8M", "58.6%"],
                        ["Cloud Services", "$11.2M", "26.5%"],
                        ["Professional Services", "$4.1M", "9.7%"],
                        ["Support & Maintenance", "$2.2M", "5.2%"],
                    ]
                ],
            },
            {
                "page_num": 3,
                "text": (
                    "APAC REGION DEEP DIVE\n\n"
                    "The APAC region showed the strongest growth at 23.6% YoY, "
                    "driven primarily by expansion in Japan (+31%), Australia (+19%), "
                    "and Singapore (+28%). Key wins include:\n\n"
                    "1. Mitsubishi Financial Group — $1.2M enterprise deal\n"
                    "2. Commonwealth Bank of Australia — $800K platform migration\n"
                    "3. DBS Bank Singapore — $650K cloud services contract\n\n"
                    "APAC headcount increased from 45 to 67 employees, with "
                    "emphasis on pre-sales engineering and customer success.\n\n"
                    "OUTLOOK & RECOMMENDATIONS\n\n"
                    "1. Increase APAC marketing budget by 40% ($2.8M → $3.9M)\n"
                    "2. Maintain R&D investment at 18% of revenue ($7.6M in Q4)\n"
                    "3. Explore strategic partnership for Latin America expansion\n"
                    "4. Accelerate cloud migration incentive program\n"
                ),
                "tables": [],
            },
        ],
    },
    "dummy_msg_002": {
        "pages": [
            {
                "page_num": 1,
                "text": (
                    "ENTERPRISE LICENSE AGREEMENT\n\n"
                    "Contract No: ELA-2025-0847\n"
                    "Effective Date: January 1, 2025\n"
                    "Expiration Date: December 31, 2027\n\n"
                    "PARTIES\n\n"
                    "Licensor: TechVendor Solutions Inc.\n"
                    "  Address: 500 Innovation Drive, San Jose, CA 95134\n"
                    "  Contact: Michael Torres, Enterprise Sales Director\n\n"
                    "Licensee: Example Corporation\n"
                    "  Address: 200 Business Park, New York, NY 10001\n"
                    "  Contact: Procurement Department\n\n"
                    "1. LICENSE GRANT\n\n"
                    "Licensor grants Licensee a non-exclusive, non-transferable license "
                    "to use the Software Platform ('Product') for up to 5,000 named users "
                    "across all Licensee locations worldwide.\n"
                ),
                "tables": [],
            },
            {
                "page_num": 2,
                "text": (
                    "2. FEES AND PAYMENT\n\n"
                    "Year | Annual Fee | Payment Due\n"
                    "Year 1 (2025) | $275,000 | January 15, 2025\n"
                    "Year 2 (2026) | $283,250 | January 15, 2026\n"
                    "Year 3 (2027) | $291,748 | January 15, 2027\n\n"
                    "Payment terms: Net 30 from invoice date.\n"
                    "Late payment penalty: 1.5% per month.\n\n"
                    "3. SERVICE LEVEL AGREEMENT (SLA)\n\n"
                    "- Platform Uptime: 99.95% monthly availability\n"
                    "- Planned Maintenance: Maximum 4 hours/month, weekends only\n"
                    "- SLA Credit: 5% credit for each 0.1% below target\n"
                    "- Maximum SLA Credit: 30% of monthly fee\n\n"
                    "4. SUPPORT TERMS\n\n"
                    "- Support Tier: Premium 24/7\n"
                    "- Critical Issues (P1): 1-hour response, 4-hour resolution target\n"
                    "- High Issues (P2): 4-hour response, 8-hour resolution target\n"
                    "- Medium Issues (P3): 8-hour response, 24-hour resolution target\n"
                    "- Low Issues (P4): 24-hour response, 72-hour resolution target\n"
                ),
                "tables": [
                    [
                        ["Year", "Annual Fee", "Payment Due"],
                        ["Year 1 (2025)", "$275,000", "January 15, 2025"],
                        ["Year 2 (2026)", "$283,250", "January 15, 2026"],
                        ["Year 3 (2027)", "$291,748", "January 15, 2027"],
                    ]
                ],
            },
            {
                "page_num": 3,
                "text": (
                    "5. DATA RESIDENCY & SECURITY\n\n"
                    "- Primary Data Center: US-East (Virginia)\n"
                    "- Disaster Recovery: US-West (Oregon)\n"
                    "- Data Encryption: AES-256 at rest, TLS 1.3 in transit\n"
                    "- Compliance: SOC 2 Type II, ISO 27001, GDPR\n"
                    "- Data Retention: Customer data retained for contract duration + 90 days\n"
                    "- Data Deletion: Complete deletion within 30 days of contract termination\n\n"
                    "6. TERMINATION\n\n"
                    "Either party may terminate with 90 days written notice for:\n"
                    "a) Material breach not cured within 30 days of notice\n"
                    "b) Insolvency or bankruptcy of the other party\n"
                    "c) Force majeure lasting more than 60 consecutive days\n\n"
                    "7. GOVERNING LAW\n\n"
                    "This Agreement shall be governed by the laws of the State of Delaware.\n\n"
                    "SIGNATURES\n\n"
                    "TechVendor Solutions Inc.: ____________________\n"
                    "Example Corporation: ____________________\n"
                    "Date: ____________________\n"
                ),
                "tables": [],
            },
        ],
    },
}


# ============================================================
# Dummy Service Functions
# ============================================================

def get_new_message_ids(history_id: Optional[str] = None) -> list[str]:
    """
    Return all dummy message IDs.
    Simulates Gmail history check.
    """
    return list(DUMMY_EMAILS.keys())


def fetch_email(message_id: str) -> Optional[dict]:
    """
    Fetch a dummy email by message ID.

    Returns full email data dict matching Gmail API structure,
    or None if message_id not found.
    """
    return DUMMY_EMAILS.get(message_id)


def get_dummy_pdf_text(message_id: str) -> Optional[dict]:
    """
    Get dummy PDF page data for a given message ID.

    Returns dict with 'pages' key containing list of
    {page_num, text, tables} dicts.
    """
    return DUMMY_PDF_TEXTS.get(message_id)


def download_attachment(message_id: str, attachment_id: str) -> Optional[bytes]:
    """
    Dummy attachment download — returns None.
    In dummy mode, PDF text is sourced from get_dummy_pdf_text() instead.
    """
    return None
