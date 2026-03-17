# Email-to-LLM Processing Pipeline — PRD & Planning Document

> **Purpose**: This document is designed to be fed into Antigravity (or any AI coding agent) to build the entire project phase-by-phase, module-by-module. Every file, function, schema, and behavior is specified with enough detail to produce a working, production-grade backend system.

---

## 1. Executive Summary

Build a complete backend system that:
1. Receives **real-time Gmail push notifications** when new emails arrive (via Google Cloud Pub/Sub)
2. Fetches the full email content + PDF attachments via Gmail API
3. Extracts and cleans text from both email body and PDFs
4. Structures the data into **XML-tagged prompts** optimized for LLM precision
5. Sends to DeepSeek (or any OpenAI-compatible LLM) for analysis
6. Stores structured results in PostgreSQL

**Key design properties**:
- **Instant** — push notifications, not polling (<10s email-to-result)
- **Reliable** — Celery retries with exponential backoff, ACID deduplication
- **Scalable** — add Celery workers horizontally, API layer stays lightweight
- **Testable** — `DUMMY_MODE=true` runs full pipeline without any external services

---

## 2. Architecture — Data Flow

```
Gmail Inbox (new email with PDF)
    │
    ▼
Gmail Push Notification → Google Pub/Sub
    │
    ▼
FastAPI Webhook: POST /api/v1/gmail-webhook
    │ (validates, returns 200 immediately)
    ▼
Celery Task Queue (Redis broker)
    │
    ▼
Celery Worker executes pipeline:
    ├─ 1. Fetch full email via Gmail API
    ├─ 2. Download PDF attachment bytes
    ├─ 3. Extract text (PyMuPDF → pdfplumber fallback)
    ├─ 4. Clean & normalize text
    ├─ 5. Build XML-structured LLM prompt
    ├─ 6. Call DeepSeek LLM API
    └─ 7. Parse JSON response → Store in PostgreSQL
    │
    ▼
Result queryable via GET /api/v1/results/{id}
```

---

## 3. Tech Stack

| Layer | Technology | Why |
|-------|-----------|-----|
| Web Framework | FastAPI (Python 3.12+) | Async-native, auto OpenAPI docs, Pydantic v2, fastest Python framework |
| Email Trigger | Gmail API + Google Cloud Pub/Sub | Real-time push to webhook. No polling, no rate limits |
| Task Queue | Celery 5 + Redis | Retries, backoff, concurrency control, horizontal scaling |
| PDF Extraction | PyMuPDF (fitz) + pdfplumber fallback | Fastest text/table extraction. Handles 95%+ of PDFs |
| LLM | OpenAI Python SDK (DeepSeek compatible) | `base_url` swap. Works with any OpenAI-compatible provider |
| Database | PostgreSQL + SQLAlchemy 2.0 Async | ACID dedup, async for FastAPI, sync for Celery, pgvector-ready |
| Logging | structlog | Structured JSON logs in production, colored console in dev |
| Deployment | Docker + docker-compose | One-command deploy. Separate containers for all services |

---

## 4. Database Schema

### Table: `email_records`

| Column | Type | Constraints | Purpose |
|--------|------|-------------|---------|
| id | UUID | PK, default uuid4 | Unique record identifier |
| gmail_message_id | VARCHAR(255) | UNIQUE, NULLABLE, INDEXED | Deduplication key |
| gmail_history_id | VARCHAR(255) | NULLABLE | Pub/Sub history reference |
| gmail_thread_id | VARCHAR(255) | NULLABLE | Thread grouping |
| sender | VARCHAR(500) | NULLABLE, INDEXED | From header |
| recipient | VARCHAR(500) | NULLABLE | To header |
| subject | VARCHAR(1000) | NULLABLE | Subject line |
| email_date | TIMESTAMPTZ | NULLABLE | Original send date |
| body_text | TEXT | NULLABLE | Cleaned plain-text body |
| body_html | TEXT | NULLABLE | Raw HTML body |
| pdf_filename | VARCHAR(500) | NULLABLE | PDF attachment name |
| pdf_text | TEXT | NULLABLE | Full extracted PDF text |
| pdf_metadata | JSONB | NULLABLE | {pages, extraction_method, errors} |
| llm_prompt | TEXT | NULLABLE | Full XML prompt sent to LLM |
| llm_response | TEXT | NULLABLE | Raw LLM response text |
| llm_structured_output | JSONB | NULLABLE | Parsed JSON from LLM |
| llm_model_used | VARCHAR(100) | NULLABLE | Model identifier |
| llm_tokens_input | INTEGER | NULLABLE | Input tokens consumed |
| llm_tokens_output | INTEGER | NULLABLE | Output tokens generated |
| llm_latency_seconds | FLOAT | NULLABLE | LLM call latency |
| status | ENUM(ProcessingStatus) | NOT NULL, INDEXED, default QUEUED | Pipeline state |
| error_message | TEXT | NULLABLE | Error details if FAILED |
| retry_count | INTEGER | default 0 | Retry attempts |
| created_at | TIMESTAMPTZ | NOT NULL, default now() | Creation time |
| updated_at | TIMESTAMPTZ | NOT NULL, auto-update | Last modification |
| completed_at | TIMESTAMPTZ | NULLABLE | Completion time |

### ProcessingStatus Enum
`QUEUED → FETCHING → EXTRACTING → PROMPTING → LLM_PROCESSING → COMPLETED | FAILED`

### Indexes
- `gmail_message_id` — UNIQUE (deduplication)
- `(status, created_at)` — Composite (monitoring queries)
- `sender` — For sender filtering

---

## 5. API Specification

All endpoints prefixed with `/api/v1`. FastAPI auto-generates docs at `/docs`.

| Method | Endpoint | Description | Body/Params |
|--------|----------|-------------|-------------|
| POST | /api/v1/gmail-webhook | Pub/Sub push receiver. Queues Celery task. Returns 200 < 10s. | Pub/Sub envelope JSON |
| POST | /api/v1/process-email | Manual trigger by Gmail message ID | `{gmail_message_id, custom_instruction?}` |
| POST | /api/v1/process-pdf | Upload PDF for direct LLM analysis (no Gmail) | Multipart: file, custom_instruction?, email_context? |
| POST | /api/v1/extract-pdf | Upload PDF → get extracted text immediately (no LLM) | Multipart: file |
| GET | /api/v1/results | Paginated list of processed records | Query: page, page_size, status? |
| GET | /api/v1/results/{id} | Full record detail | Path: id (UUID) |
| GET | /api/v1/stats | Aggregate statistics | None |
| GET | /api/v1/health | Health check (DB + Redis) | None |
| GET | / | Root — service info, links to docs | None |

---

## 6. LLM Prompt Engineering (Critical Module)

### 6.1 XML Prompt Structure

```xml
<context>
  <email>
    <from>{sender}</from>
    <to>{recipient}</to>
    <subject>{subject}</subject>
    <date>{date}</date>
    <body>{cleaned plain-text email body}</body>
  </email>
  <attachments>
    <pdf filename="{name}" pages="{count}" extraction_method="{method}">
      <page number="1">{page 1 text}</page>
      <page number="2">{page 2 text}</page>
      <table page="1" index="1">{pipe-delimited table}</table>
    </pdf>
  </attachments>
</context>

<instruction>{analysis task}</instruction>
```

### 6.2 Why XML?
- LLMs treat XML tags as **semantic boundaries** → prevents cross-contamination of email vs PDF content
- Per-page tags allow the LLM to **cite specific page numbers**
- Tables tagged separately for **distinct tabular reasoning**
- Special characters must be XML-escaped (`& → &amp;`, `< → &lt;`, `> → &gt;`)

### 6.3 System Prompt
Send as the `system` message in chat completions:
> "You are a precise document analysis assistant. You receive email content and attached PDF documents. Your task is to: 1) Carefully read and understand both the email body and any attached PDF content. 2) Identify key information, data points, action items, and critical details. 3) Provide a structured analysis based on the instruction given. Rules: Be precise and factual. Only reference information present in the provided documents. When citing numbers or data, include the exact figures. If information is ambiguous or missing, explicitly state that. Structure your response as valid JSON when requested. Reference page numbers when citing PDF content."

### 6.4 Default JSON Output Schema
When no custom instruction is provided, request this structure:

```json
{
  "summary": "2-3 sentence summary",
  "sender_intent": "What does the sender want?",
  "key_data_points": ["numbers, dates, facts"],
  "action_items": ["required actions"],
  "deadlines": ["time-sensitive items"],
  "risks_or_concerns": ["red flags"],
  "questions_to_address": ["explicit questions"],
  "document_type": "report|contract|invoice|...",
  "confidence_score": 0.0-1.0
}
```

### 6.5 JSON Response Parsing
Handle edge cases: markdown code fences (`\`\`\`json ... \`\`\``), conversational preamble before JSON, trailing text after closing brace. Strategy: strip fences → `json.loads()` → find first `{` and last `}` → parse substring. If all fails, store raw text and set `llm_structured_output = null`.

---

## 7. PDF Extraction Engine

### 7.1 Dual-Engine Strategy
**Primary**: PyMuPDF (`import fitz`) — fastest, handles 95% of PDFs.
**Fallback**: pdfplumber — better for complex tables. Used only when PyMuPDF fails.

### 7.2 Output: PDFExtractionResult
```python
class PDFExtractionResult:
    filename: str
    total_pages: int
    pages: list[dict]  # [{page_num, text, tables: [list[list]]}]
    full_text: str
    metadata: dict
    extraction_method: str  # "pymupdf" | "pdfplumber" | "dummy"
    errors: list[str]
    
    def to_llm_text(self) -> str:
        # Returns: "[Page 1]\n{text}\n\n[Page 1 - Table 1]\n{table}\n\n[Page 2]\n..."
    
    def to_dict(self) -> dict:
        # Serializable representation
```

### 7.3 Text Cleaning (app/utils/text_processing.py)
Required functions:
- `html_to_text(html)` — strip tags, remove script/style, block elements → newlines
- `clean_text(text)` — remove invisible chars, collapse whitespace/newlines, strip per line
- `clean_pdf_text(text)` — fix ligatures (fi, fl, ffi, ffl), fix broken hyphenation, remove page numbers
- `truncate_text(text, max_chars=50000)` — preserve sentence boundaries, add truncation notice
- `estimate_token_count(text)` — rough estimate at ~4 chars/token

---

## 8. Celery Task Pipeline

### 8.1 Tasks

| Task | Trigger | Steps |
|------|---------|-------|
| `process_email_notification(history_id)` | Gmail webhook | Get new message IDs → deduplicate → queue each |
| `process_single_email(message_id, ...)` | Notification task / manual API | Fetch → download PDF → extract → prompt → LLM → store |
| `process_uploaded_pdf(pdf_b64, filename, ...)` | PDF upload API | Decode → extract → prompt → LLM → store |
| `renew_gmail_watch()` | Celery Beat (every 6 days) | Re-register Gmail push notification watch |

### 8.2 Configuration

| Setting | Value | Purpose |
|---------|-------|---------|
| max_retries | 3 | Max retry attempts |
| retry_backoff | True (exponential) | 30s → 60s → 120s |
| retry_backoff_max | 600s | Max 10min between retries |
| retry_jitter | True | Prevent thundering herd |
| task_time_limit | 300s | Hard kill at 5 minutes |
| task_soft_time_limit | 240s | Soft limit at 4 minutes |
| task_acks_late | True | Acknowledge after completion |
| worker_prefetch_multiplier | 1 | One task per thread |

---

## 9. Dummy Mode (Critical for Development)

When `DUMMY_MODE=true`:

| Component | Behavior |
|-----------|----------|
| Gmail webhook | Accepts any POST, processes dummy_msg_001 |
| Gmail fetch | Returns pre-defined dummy email data |
| PDF download | Returns null (uses dummy text) |
| PDF extraction | Uses `extract_from_dummy()` with pre-defined text |
| LLM call | Returns mock JSON (if no API key) |
| Database | Fully functional (stores dummy results) |

### Required Dummy Emails (2 minimum)

**Email 1 — Financial Report**:
- From: finance@example.com
- Subject: "Q3 Financial Report - Action Required"
- Body: Revenue highlights ($42.3M, +15% YoY), margin data, 3 explicit questions
- PDF: Regional/product revenue tables, key metrics, APAC growth analysis

**Email 2 — Contract Renewal**:
- From: legal@vendor.com
- Subject: "Contract Renewal - Enterprise License Agreement"
- Body: Fee, term, SLA, support summary
- PDF: Full contract terms — parties, fees, SLA percentages, support response times, data residency

---

## 10. File Structure (Exact)

```
email-llm-pipeline/
├── planning.md                           # This document
├── requirements.txt                      # Pinned Python dependencies
├── Dockerfile                            # Python 3.12-slim, system deps, pip install, uvicorn CMD
├── docker-compose.yml                    # api, worker, beat, flower, postgres, redis
├── .env.example                          # All env vars with comments
├── app/
│   ├── __init__.py
│   ├── main.py                           # FastAPI app + lifespan + CORS + router includes
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py                     # Pydantic Settings, @lru_cache singleton
│   │   ├── database.py                   # SQLAlchemy async + sync engines, Base, session factories
│   │   └── logging_config.py             # structlog: JSON prod, colored dev
│   ├── api/
│   │   ├── __init__.py
│   │   ├── webhook.py                    # POST /api/v1/gmail-webhook
│   │   └── routes.py                     # All other endpoints
│   ├── models/
│   │   ├── __init__.py
│   │   └── email_record.py              # EmailRecord model + ProcessingStatus enum
│   ├── schemas/
│   │   ├── __init__.py
│   │   └── email.py                      # All Pydantic v2 request/response schemas
│   ├── services/
│   │   ├── __init__.py
│   │   ├── gmail_service.py             # Production Gmail client (delegates to dummy)
│   │   ├── dummy_gmail.py               # 2 dummy emails + dummy PDF text
│   │   ├── pdf_service.py               # PyMuPDF + pdfplumber + extract_from_dummy
│   │   └── llm_service.py              # XML prompt builder + OpenAI client + mock
│   ├── workers/
│   │   ├── __init__.py
│   │   ├── celery_app.py               # Celery config + beat schedule
│   │   └── tasks.py                     # 4 pipeline tasks
│   └── utils/
│       ├── __init__.py
│       └── text_processing.py           # html_to_text, clean_text, clean_pdf_text, etc.
├── scripts/
│   └── setup_gmail_watch.py             # One-time Gmail watch registration
├── tests/
│   ├── __init__.py
│   ├── test_pdf_service.py
│   ├── test_llm_service.py
│   ├── test_webhook.py
│   └── test_pipeline.py
└── docs/
    └── setup_google_cloud.md            # Production Google Cloud setup guide
```

---

## 11. Implementation Phases (Build in Order)

### Phase 1: Foundation & Configuration
**Files**: requirements.txt, Dockerfile, docker-compose.yml, .env.example, app/main.py, app/core/config.py, app/core/database.py, app/core/logging_config.py, app/models/email_record.py, app/schemas/email.py, all __init__.py
**Validate**: `docker-compose up` → FastAPI at :8000 → GET / returns service info → GET /api/v1/health returns healthy → DB tables auto-created

### Phase 2: Text Processing Utilities
**Files**: app/utils/text_processing.py
**Validate**: html_to_text strips tags, clean_pdf_text fixes ligatures/hyphenation, truncate_text preserves sentences

### Phase 3: Dummy Gmail Service
**Files**: app/services/dummy_gmail.py
**Validate**: get_new_messages() returns 2 IDs, fetch_email() returns complete data, get_dummy_pdf_text() returns realistic content

### Phase 4: Gmail API Service
**Files**: app/services/gmail_service.py
**Validate**: DUMMY_MODE=true delegates all calls to dummy. All methods functional with dummy data.

### Phase 5: PDF Extraction Engine
**Files**: app/services/pdf_service.py
**Validate**: extract_from_dummy() returns PDFExtractionResult, to_llm_text() has [Page N] markers, real PDF extraction works via /api/v1/extract-pdf

### Phase 6: LLM Service
**Files**: app/services/llm_service.py
**Validate**: build_prompt() produces valid XML, XML escaping works, call_llm() returns mock when no key, JSON parser handles code fences

### Phase 7: Celery Pipeline
**Files**: app/workers/celery_app.py, app/workers/tasks.py
**Validate**: Worker connects to Redis, process_single_email('dummy_msg_001') runs full pipeline, record in DB with status=COMPLETED

### Phase 8: API Endpoints
**Files**: app/api/webhook.py, app/api/routes.py
**Validate**: Webhook queues task, results endpoints work with pagination, PDF upload works, stats return aggregates

### Phase 9: Tests & Docs
**Files**: All test files, scripts/setup_gmail_watch.py, docs/setup_google_cloud.md
**Validate**: `pytest` passes all tests, full integration test runs in dummy mode

---

## 12. Environment Variables

| Variable | Default | Required | Description |
|----------|---------|----------|-------------|
| DATABASE_URL | postgresql+asyncpg://emailllm:emailllm@localhost:5432/email_llm | Yes | Async PG connection |
| DATABASE_URL_SYNC | postgresql://emailllm:emailllm@localhost:5432/email_llm | Yes | Sync PG (Celery) |
| REDIS_URL | redis://localhost:6379/0 | Yes | Redis connection |
| CELERY_BROKER_URL | redis://localhost:6379/0 | Yes | Celery broker |
| CELERY_RESULT_BACKEND | redis://localhost:6379/1 | Yes | Celery results |
| DUMMY_MODE | true | Yes | Enable dummy services |
| APP_ENV | development | No | dev / production |
| LOG_LEVEL | INFO | No | DEBUG/INFO/WARNING/ERROR |
| SECRET_KEY | dev-secret | Prod | Auth secret |
| LLM_API_KEY | (empty) | Prod | DeepSeek API key |
| LLM_BASE_URL | https://api.deepseek.com | No | LLM API base URL |
| LLM_MODEL | deepseek-chat | No | Model name |
| LLM_MAX_TOKENS | 4096 | No | Max response tokens |
| LLM_TEMPERATURE | 0.1 | No | Low = precise |
| GMAIL_CREDENTIALS_JSON | (empty) | Prod | Google OAuth creds |
| GMAIL_TOKEN_JSON | (empty) | Prod | Google OAuth token |
| GMAIL_USER_EMAIL | me | Prod | Gmail user |
| GOOGLE_CLOUD_PROJECT_ID | (empty) | Prod | GCP project |
| GOOGLE_PUBSUB_TOPIC | (empty) | Prod | Pub/Sub topic |
| GOOGLE_PUBSUB_SUBSCRIPTION | (empty) | Prod | Pub/Sub subscription |

---

## 13. Docker Compose Services

| Service | Image | Ports | Purpose |
|---------|-------|-------|---------|
| api | Dockerfile | 8000 | FastAPI (uvicorn --reload) |
| worker | Dockerfile | - | Celery worker (concurrency=4) |
| beat | Dockerfile | - | Celery Beat (Gmail watch renewal) |
| flower | Dockerfile | 5555 | Celery monitoring |
| postgres | postgres:16-alpine | 5432 | PostgreSQL |
| redis | redis:7-alpine | 6379 | Redis broker + backend |

Health checks required on postgres and redis. API and worker depend on both with `condition: service_healthy`. Docker-compose env vars override .env with container hostnames.

---

## 14. Non-Functional Requirements

| Requirement | Target | How |
|-------------|--------|-----|
| Latency | <10s email-to-result | Push notification + direct Celery dispatch |
| Throughput | 1000+ emails/day | Horizontal worker scaling |
| Deduplication | Zero duplicates | gmail_message_id UNIQUE + check before queue |
| Resilience | Auto-recover from LLM failures | Exponential backoff, 3 retries |
| API response | <200ms for webhook | Queue-only (no blocking) |
| PDF limit | 50MB | API validation |
| Text truncation | 50K chars per block | Sentence-boundary truncation |
