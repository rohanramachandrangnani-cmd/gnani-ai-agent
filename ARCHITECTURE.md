# Gnani AI Agent — Architecture Document

> **Track B: Tech Lead Submission**
> A real-world agentic data cleaning and analytics platform that eliminates the 2–4 hour daily grunt-work of manual spreadsheet wrangling.

---

## 1. The Problem

### What I Experienced
Working with operations teams at an Indian edtech startup, I watched data processors spend **2–4 hours daily** doing the exact same thing:
1. Receive CSV/Excel dumps from 5–10 different vendors, each with different column names and formats.
2. Manually map columns like `CUST_MOBILE` → `Phone Number`, `DOB` → `Date of Birth`.
3. Normalize phone numbers (strip `+91`, remove dashes), standardize dates (`MM/DD/YYYY` vs `DD-MM-YY`).
4. Flag duplicates, mark paid records, email the clean file to the next team.

This wasn't a script problem — it was a **system** problem. Every vendor's schema was different. The mappings they learned over months were stored in their heads. When someone was sick, the whole pipeline stalled.

### Why It's Hard
- **Schema drift**: Vendor A renames `Customer Phone` to `Mobile No.` without notice.
- **Multi-tenant state**: Each client has different target schemas, learned mappings, alert rules.
- **Data quality is invisible**: Nobody catches that 8% of phone numbers have 9 digits until it's too late.
- **AI isn't plug-and-play for tabular data**: You can't just send 500K rows of PII to an LLM.

### How I Scoped It
I scoped to the **end-to-end data cleaning lifecycle** — from ingestion (file upload + REST APIs) through AI-powered analysis to export and automated alerting. Explicitly excluded: real-time streaming, multi-user auth, and deployment orchestration. Those are V2.

---

## 2. System Architecture

### High-Level Component Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                    Streamlit Dynamic Dashboard (app.py)              │
│            Widget-based Grid Layout Engine + Theme Engine            │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────┐ ┌──────────────┐  │
│  │  Upload  │ │   API    │ │  Data    │ │  AI  │ │    Charts    │  │
│  │  Widget  │ │Connector │ │ Builder  │ │ Chat │ │ (4 types)    │  │
│  └────┬─────┘ └────┬─────┘ └────┬─────┘ └──┬───┘ └──────┬───────┘  │
│       │            │            │           │            │          │
├───────┼────────────┼────────────┼───────────┼────────────┼──────────┤
│       ▼            ▼            ▼           ▼            ▼          │
│  ┌─────────────────────────────────────────────────────────────┐    │
│  │              Session State (Streamlit)                      │    │
│  │   raw_df │ processed_df │ widgets[] │ theme{} │ active_client   │
│  └────────────────────────────┬────────────────────────────────┘    │
└───────────────────────────────┼──────────────────────────────────────┘
                                │
        ┌───────────────────────┼───────────────────────────┐
        │                       │                           │
   ┌────▼────┐           ┌──────▼──────┐            ┌───────▼───────┐
   │processor│           │  ai_engine  │            │   analytics   │
   │  .py    │           │    .py      │            │     .py       │
   │         │           │             │            │               │
   │• Column │           │• Dual LLM   │            │• DataProfiler │
   │  mapping│           │  (Gemini +  │            │• ChartFactory │
   │• Phone  │           │   OpenAI)   │            │• Outlier det. │
   │  normal.│           │• Rate limit │            │• Trend, Seg.  │
   │• Date   │           │• Privacy    │            │• Correlation  │
   │  std.   │           │  (metadata  │            │               │
   │• Export │           │   only)     │            └───────────────┘
   └─────────┘           └─────────────┘
        │                       │
        │    ┌──────────────────┤
        │    │                  │
   ┌────▼────▼──┐    ┌─────────▼──────────┐   ┌───────────────────┐
   │ database.py│    │transformation      │   │   scheduler.py    │
   │            │    │ _learner.py         │   │                   │
   │ SQLite WAL │    │                     │   │• APScheduler      │
   │ + Fernet   │    │• Reverse-engineer   │   │• Recurring pulls  │
   │ encryption │    │  manual transforms  │   │• Alert evaluation │
   │            │    │• Learn mappings     │   │• Email triggers   │
   │ 8 tables:  │    │  from I/O pairs     │   │                   │
   │ • schemas  │    └─────────────────────┘   └────────┬──────────┘
   │ • mappings │                                       │
   │ • endpoints│                              ┌────────▼──────────┐
   │ • alerts   │                              │    mailer.py      │
   │ • insights │                              │                   │
   │ • tasks    │                              │• Plain/HTML email │
   │ • rules   │                              │• Alert emails     │
   │ • layouts  │                              │• XSS protection   │
   └────────────┘                              └───────────────────┘
```

### Data Flow

```
File Upload / API Pull
        │
        ▼
   raw_df (Session State)
        │
        ├──► AI Engine (metadata only, never raw PII)
        │       └──► Insights, Anomalies, Suggestions, Reports
        │
        ├──► Analytics Engine (local, in-process)
        │       └──► Charts, Profiling, Correlations
        │
        ├──► Processor (column map + normalize)
        │       └──► processed_df
        │               ├──► Excel/CSV Export
        │               └──► Email Report
        │
        └──► Transformation Learner (offline)
                └──► Learns rules from input/output file pairs
                        └──► Saved to DB for future auto-application
```

---

## 3. Key Design Decisions

### Decision 1: Dual-LLM with Privacy Guard
**Choice**: Gemini primary + OpenAI fallback. Send only statistical metadata to LLMs, never raw data.

**Why**: Free-tier Gemini has generous quotas but occasionally fails. OpenAI is the safety net. More critically — the users uploading data are handling customer PII (phone numbers, names, loan amounts). Sending raw rows to an LLM is a compliance risk.

**Alternative considered**: Running a local LLM (Ollama). Rejected because the target users are non-technical operations people using commodity laptops. A 7B model won't run.

**What would change my mind**: If data residency requirements get stricter (e.g., RBI mandates), I'd add an Ollama option for on-prem deployment.

### Decision 2: Widget-Based Dynamic Layout Engine
**Choice**: Store layout config (widget type, grid row, column span) as JSON in SQLite, render dynamically with Streamlit columns.

**Why**: Different clients have different workflows. The loan-processing team needs Upload + Data Builder + Charts. The analytics team wants AI Chat + Charts + API Connector. A static tab layout forces everyone into the same workflow.

**Alternative considered**: Streamlit's built-in `st.tabs()`. Simpler, but forces a linear left-to-right flow that doesn't match how these teams work.

### Decision 3: Transformation Learner (Reverse-Engineering Module)
**Choice**: Accept a raw file and a manually-processed file, automatically deduce the mapping rules, normalization logic, and filters applied.

**Why**: This is the most impactful feature for adoption. Instead of asking users to configure rules from scratch, they upload an example of "here's the input and here's what I did". The system figures out the rest using data overlap analysis (70% weight) + header fuzzy matching (30% weight).

**Trade-off**: This approach works well for deterministic transforms (rename, reformat, filter) but can't learn arbitrary business logic (e.g., "mark as paid if column X > 0 AND column Y = 'Active'"). For that, I'd need a rules DSL — scoped for V2.

### Decision 4: SQLite + WAL Mode + Fernet Encryption
**Choice**: Single-file SQLite database with WAL journaling and Fernet-encrypted auth credentials.

**Why**: Zero-config deployment. No Postgres to manage. WAL mode allows concurrent reads during writes. Fernet encrypts API keys and tokens at rest — even if someone copies the `.db` file, credentials are unreadable without the key.

**Alternative considered**: PostgreSQL with pg_crypto. Overkill for a single-user/small-team tool. Adds deployment complexity that defeats the purpose.

**What would change my mind**: >10 concurrent users or >1M rows in the pipeline. At that point, SQLite's write lock becomes a bottleneck and I'd migrate to Postgres.

### Decision 5: Rate Limiting as a First-Class Concern
**Choice**: Sliding-window rate limiter baked into the AI Engine class (not middleware).

**Why**: Free-tier API keys have tight quotas (15 RPM for Gemini Flash). Without rate limiting, a curious user clicking "Generate Insights" repeatedly burns through the daily quota in 5 minutes. The rate limiter lives in-process because this is a single-user tool — no need for Redis.

---

## 4. Failure Modes

### What Breaks

| Failure | Behavior | Mitigation |
|---------|----------|------------|
| Gemini API down | Falls back to OpenAI automatically | Dual-provider routing in `_call_llm()` |
| Both AI APIs down | Returns user-facing error, app continues working without AI | `is_available` property guard |
| Rate limit hit | Shows "wait X seconds" message, doesn't crash | Sliding-window `RateLimiter` class |
| Malformed upload file | Catches `pd.read_csv` exceptions, shows error, doesn't corrupt state | `safe_load_file()` try/except |
| SSRF attack via API Connector | Blocks private IPs, metadata endpoints, non-HTTP schemes | `validate_url()` with DNS resolution |
| Fernet key missing | Auto-generates key, warns user (data encrypted but key volatile) | Graceful fallback in `_get_fernet()` |
| SQLite locked | 5-second busy timeout + WAL mode prevents most lock contention | `PRAGMA busy_timeout=5000` |
| Email credentials wrong | Returns `(False, error_message)`, never crashes the app | All mailer functions return status tuples |

### What I Would Improve With More Time

1. **Undo system**: Currently no way to revert a transformation. I'd add a snapshot-based undo using `processed_df` history stack.
2. **WebSocket real-time sync**: The scheduler runs in-process (APScheduler). In production, I'd move it to Celery + Redis for proper distributed task execution.
3. **Auth layer**: No user authentication currently. For multi-tenant deployments, I'd add OAuth2 with role-based access to client workspaces.
4. **Test coverage**: No automated tests yet. I'd add pytest with fixtures for the processor, AI engine (mocked), and database layers.
5. **Streaming large files**: Files are loaded fully into memory. For 500K+ rows, I'd switch to chunked reading with Dask or Polars.

---

## 5. Tech Stack

| Layer | Technology | Rationale |
|-------|-----------|-----------|
| Frontend | Streamlit (Python) | Fastest way to build data-centric UIs. No JS needed for the target audience. |
| AI | Gemini 2.5 Flash + GPT-4o-mini | Free tiers, complementary strengths. Gemini for speed, OpenAI for reliability. |
| Database | SQLite + WAL | Zero-config, single-file, supports concurrent reads. |
| Encryption | Fernet (cryptography lib) | Symmetric encryption for API keys at rest. Simple, auditable. |
| Charts | Plotly | Interactive, dark-theme ready, exports as HTML. |
| Scheduling | APScheduler | In-process background tasks without infrastructure. |
| Styling | Custom CSS (Glassmorphic) | Cyberpunk neon theme with CSS variable injection for runtime customization. |

---

## 6. Module Breakdown

| File | Lines | Purpose |
|------|-------|---------|
| `app.py` | 248 | Main dashboard, layout engine, widget dispatcher, theme injection |
| `ai_engine.py` | 337 | Dual-LLM orchestrator, rate limiter, privacy-safe metadata extractor |
| `database.py` | 497 | SQLite persistence, Fernet encryption, 8-table schema, migration logic |
| `analytics.py` | 262 | DataProfiler (stats, outliers, trends, segments) + ChartFactory (7 chart types) |
| `ui_components.py` | 168 | Widget renderers (upload, API connector, data builder, AI chat, charts) |
| `processor.py` | 115 | Column mapping, phone normalization, date standardization, export |
| `scheduler.py` | 242 | Singleton APScheduler, alert evaluation with operator mapping |
| `transformation_learner.py` | 115 | Reverse-engineers transformations from input/output file pairs |
| `mailer.py` | 165 | Plain/HTML email, alert notifications, XSS protection |
| `api_connector.py` | 201 | REST client with SSRF protection, auth handling, JSON path extraction |
| `config.py` | 74 | Centralized configuration, env loading, constants |

**Total**: ~2,424 lines across 11 modules.

---

## 7. Security Model

```
┌─────────────────────────────────────────────────┐
│                 Security Layers                  │
├─────────────────────────────────────────────────┤
│ 1. SSRF Protection (api_connector.py)           │
│    • Block private IPs (127.*, 10.*, 192.168.*) │
│    • Block metadata endpoints (169.254.*)        │
│    • DNS resolution validation                   │
│    • HTTP/HTTPS only                             │
├─────────────────────────────────────────────────┤
│ 2. AI Privacy Guard (ai_engine.py)              │
│    • Only statistical metadata sent to LLMs      │
│    • No raw PII rows ever leave the system       │
│    • Column classification uses metadata only    │
├─────────────────────────────────────────────────┤
│ 3. Credential Encryption (database.py)          │
│    • API keys encrypted with Fernet at rest      │
│    • Auto-key generation with restart warning    │
├─────────────────────────────────────────────────┤
│ 4. Email XSS Protection (mailer.py)             │
│    • All user values HTML-escaped before inject  │
│    • Template injection prevented                │
├─────────────────────────────────────────────────┤
│ 5. Input Validation (config.py + processor.py)  │
│    • File size limits (200MB)                    │
│    • Row count limits (500K)                     │
│    • Date coercion warnings                      │
└─────────────────────────────────────────────────┘
```

---

*Built by Rohan — April 2026*
*For the Build at Damco Challenge (Track B: Tech Lead)*
