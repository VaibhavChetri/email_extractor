# 📧 Email-to-LLM Processing Pipeline

A production-grade backend system that automatically processes Gmail emails with PDF attachments, extracts text, analyzes content using DeepSeek AI, and stores structured results.

---

## 🧠 What Does This System Do? (Simple Explanation)

Think of this system as an **automated email assistant** that:

1. **Watches your Gmail** — listens for new emails arriving
2. **Reads the email** — extracts the sender, subject, body text
3. **Opens PDF attachments** — reads all the text from attached PDFs (including tables)
4. **Sends everything to AI** — DeepSeek AI analyzes the content
5. **Saves the results** — stores everything in a database you can query

```
📧 Email arrives in Gmail
        ↓
🔔 Google tells our system "new email!"
        ↓
🖥️ Our server receives the notification
        ↓
📋 Puts a "job" in the queue (like a restaurant order ticket)
        ↓
🧑‍🍳 A worker picks up the job and:
   1. Fetches the email from Gmail
   2. Downloads the PDF attachment
   3. Reads all the text from the PDF
   4. Sends everything to DeepSeek AI
   5. AI analyzes it and sends back a summary
        ↓
💾 Everything is saved in the database
        ↓
📊 You can view results via the API
```

---

## 🏗️ Architecture

```
Gmail Inbox → Google Pub/Sub → FastAPI Webhook → Celery Queue → Worker Pipeline → PostgreSQL
                                                                      ↓
                                           Fetch Email → Extract PDF → Build XML Prompt → DeepSeek LLM → Store Result
```

| Component | Role | Analogy |
|-----------|------|---------|
| **FastAPI** | Web server — handles API requests | 🍳 Kitchen (takes orders) |
| **Celery Workers** | Background processing | 🧑‍🍳 Kitchen staff (does the actual work) |
| **PostgreSQL** | Database — stores all data | 📋 Recipe book (remembers everything) |
| **Redis** | Message broker between API and workers | 📬 Message board (passes order tickets) |
| **Flower** | Monitoring dashboard | 📊 Manager's dashboard |
| **Docker Compose** | Runs all services together | 📦 Restaurant-in-a-box |

---

## 📁 Project Structure

```
Email_Extractor_Proj/
├── app/
│   ├── main.py                       # FastAPI app entry point
│   ├── core/
│   │   ├── config.py                 # Environment variable management
│   │   ├── database.py               # Database connections (async + sync)
│   │   └── logging_config.py         # Structured logging
│   ├── api/
│   │   ├── webhook.py                # Gmail push notification receiver
│   │   └── routes.py                 # 7 API endpoints
│   ├── models/
│   │   └── email_record.py           # Database table (25 columns)
│   ├── schemas/
│   │   └── email.py                  # Request/response validation
│   ├── services/
│   │   ├── dummy_gmail.py            # Fake email data for testing
│   │   ├── gmail_service.py          # Gmail API client
│   │   ├── pdf_service.py            # PDF text extraction engine
│   │   └── llm_service.py            # AI prompt builder + response parser
│   ├── workers/
│   │   ├── celery_app.py             # Task queue configuration
│   │   └── tasks.py                  # 4 background processing tasks
│   └── utils/
│       └── text_processing.py        # Text cleaning utilities
├── tests/                            # 46 automated tests
│   ├── test_llm_service.py           # AI service tests (17 tests)
│   ├── test_pdf_service.py           # PDF extraction tests (8 tests)
│   ├── test_pipeline.py              # Full pipeline integration tests (17 tests)
│   └── test_webhook.py               # Webhook endpoint tests (4 tests)
├── scripts/
│   └── setup_gmail_watch.py          # One-time Gmail setup script
├── docs/
│   └── setup_google_cloud.md         # Google Cloud setup guide
├── Dockerfile                        # Container image definition
├── docker-compose.yml                # All 6 services orchestration
├── requirements.txt                  # Python dependencies
├── .env.example                      # Environment variable template
├── .gitignore
└── pytest.ini                        # Test configuration
```

---

## 📊 Where Is the Data Stored?

Everything gets stored in a **PostgreSQL database** in a table called `email_records`. Think of it like a giant spreadsheet with 25 columns:

| Column | What It Stores |
|--------|---------------|
| `sender` | Who sent the email |
| `subject` | Email subject line |
| `body_text` | Cleaned email body text |
| `pdf_filename` | Name of the PDF attachment |
| `pdf_text` | All text extracted from the PDF |
| `pdf_metadata` | PDF details (pages, extraction method) |
| `llm_prompt` | The full prompt sent to the AI |
| `llm_response` | What the AI responded |
| `llm_structured_output` | AI's analysis in organized JSON |
| `status` | Processing status (QUEUED → COMPLETED) |
| `llm_latency_seconds` | How long the AI took to respond |

The database model is defined in [`app/models/email_record.py`](app/models/email_record.py).

---

## 🐳 What Is Docker and Why Do We Need It?

**Docker is like a "restaurant-in-a-box."** 📦

Without Docker, you'd have to manually install and configure PostgreSQL, Redis, and all other services individually. With Docker, **one command** sets up everything:

```bash
docker-compose up --build
```

This starts all 6 services automatically:
- **API Server** (port 8000) — handles web requests
- **Celery Worker** — processes emails in the background
- **Celery Beat** — schedules periodic tasks (Gmail watch renewal)
- **Flower** (port 5555) — monitoring dashboard
- **PostgreSQL** (port 5432) — database
- **Redis** (port 6379) — message broker

---

## 🚀 Quick Start

### Option 1: Run Tests (No Docker needed)

```bash
# Install dependencies
pip install -r requirements.txt

# Run all 46 tests
DUMMY_MODE=true python -m pytest tests/ -v
```

### Option 2: Start API Only (Local Development)

```bash
# Start with SQLite (no PostgreSQL needed)
DUMMY_MODE=true \
DATABASE_URL="sqlite+aiosqlite:///./test.db" \
DATABASE_URL_SYNC="sqlite:///./test.db" \
python -m uvicorn app.main:app --reload --port 8000
```

Then visit **http://localhost:8000/docs** for interactive API documentation.

### Option 3: Full Stack (Docker)

```bash
# Copy environment template
cp .env.example .env

# Start all services
docker-compose up --build
```

Then visit:
- **API Docs**: http://localhost:8000/docs
- **Flower Monitor**: http://localhost:5555
- **Health Check**: http://localhost:8000/api/v1/health

---

## ✅ Test Results

All **46 tests pass** in under 1 second:

```
tests/test_llm_service.py    17 tests  ✅ All pass
tests/test_pdf_service.py     8 tests  ✅ All pass
tests/test_pipeline.py       17 tests  ✅ All pass
tests/test_webhook.py         4 tests  ✅ All pass

======================== 46 passed in 0.84s ========================
```

### What's Tested:

| Test Suite | What It Verifies |
|-----------|-----------------|
| **LLM Service** | XML prompt building, XML character escaping, JSON response parsing (7 edge cases), mock AI responses, constants |
| **PDF Service** | Page-by-page text extraction, table rendering, dummy PDF extraction, empty PDF handling |
| **Full Pipeline** | HTML→text conversion, PDF text cleaning (ligatures, page numbers), text truncation, Gmail dummy service, complete end-to-end flow (fetch→extract→prompt→AI→parse) |
| **Webhook** | Gmail notification handling, empty/invalid request handling, root endpoint |

---

## 🔌 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | Service info and endpoint listing |
| `POST` | `/api/v1/gmail-webhook` | Gmail push notification receiver |
| `POST` | `/api/v1/process-email` | Manually process a specific email |
| `POST` | `/api/v1/process-pdf` | Upload PDF for AI analysis |
| `POST` | `/api/v1/extract-pdf` | Upload PDF, get extracted text only |
| `GET` | `/api/v1/results` | Paginated list of processed records |
| `GET` | `/api/v1/results/{id}` | Single record detail |
| `GET` | `/api/v1/stats` | Aggregate processing statistics |
| `GET` | `/api/v1/health` | Health check (DB + Redis status) |

---

## ⚙️ Environment Variables

Copy `.env.example` to `.env` and configure:

| Variable | Default | Description |
|----------|---------|-------------|
| `DUMMY_MODE` | `true` | Use fake data for testing |
| `DATABASE_URL` | PostgreSQL URL | Async database connection |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection |
| `LLM_API_KEY` | (empty) | DeepSeek API key |
| `LLM_MODEL` | `deepseek-chat` | LLM model to use |
| `GMAIL_USER_EMAIL` | `me` | Gmail account to monitor |

See [`.env.example`](.env.example) for all variables.

---

## 🛠️ Tech Stack

- **FastAPI** — async web framework
- **SQLAlchemy** — database ORM (async + sync)
- **Celery** — distributed task queue
- **Redis** — message broker & result backend
- **PostgreSQL** — relational database
- **PyMuPDF + pdfplumber** — dual-engine PDF extraction
- **OpenAI SDK** — LLM integration (configured for DeepSeek)
- **structlog** — structured JSON logging
- **Docker Compose** — container orchestration
- **Pydantic v2** — data validation

---

## 📜 License

MIT License
