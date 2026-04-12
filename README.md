# 🧠 Gnani AI Agent

> **An intelligent, agentic data cleaning and analytics platform that eliminates hours of manual spreadsheet wrangling.**

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.30+-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)](https://streamlit.io)
[![Gemini](https://img.shields.io/badge/Gemini_2.5-Flash-4285F4?style=flat-square&logo=google&logoColor=white)](https://ai.google.dev)
[![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)

---

## The Problem

Operations teams spend **2–4 hours daily** manually cleaning vendor data dumps — renaming columns, normalizing phone numbers, standardizing dates, flagging duplicates, and emailing cleaned files downstream. Every vendor uses different schemas. The mappings are stored in people's heads. When someone is absent, the pipeline breaks.

**Gnani AI Agent** turns this into a **5-minute drag-and-drop workflow** with AI-powered insights, automated alerting, and a self-learning transformation engine.

---

## ✨ Key Features

### 🏗️ Dynamic Widget Dashboard
- Configurable grid layout — drag widgets to create your workflow
- Cyberpunk glassmorphic UI with runtime theme customization
- Per-client workspace isolation

### 🤖 Dual-LLM AI Engine
- **Gemini 2.5 Flash** (primary) + **GPT-4o-mini** (fallback)
- Natural language questions: *"What's the average loan amount for customers in Mumbai?"*
- Auto-generated insights, anomaly detection, transformation suggestions
- **Privacy-first**: Only statistical metadata sent to LLMs — never raw PII

### 🔄 Smart Data Processor
- Fuzzy column mapping with memory (learns from past corrections)
- Phone number normalization (Indian +91 default)
- Date format standardization with data-loss warnings
- Excel/CSV export

### 🧬 Transformation Learner
- Upload a raw file and its manually-processed version
- System reverse-engineers the rules (column mappings, filters, transforms)
- Saves learned rules for future auto-application

### 🔌 REST API Connector
- Configure and save API endpoints with auth (Bearer, API Key, Basic)
- JSON path extraction for nested responses
- **SSRF protection**: Blocks private IPs, metadata endpoints, non-HTTP schemes

### 📊 Analytics Engine
- Data profiling (quality score, nulls, duplicates)
- Interactive Plotly charts (histograms, pie, correlation heatmaps, scatter)
- Outlier detection (IQR + Z-Score methods)
- Time-series trend analysis and segmentation

### ⏰ Background Scheduler
- Recurring API pulls on configurable intervals
- Alert rules with condition evaluation against live data
- Email notifications (plain text + styled HTML)

### 🔐 Security
- Fernet encryption for stored API credentials
- HTML-escaped email templates (XSS prevention)
- Input validation (200MB file limit, 500K row cap)
- SSRF protection with DNS resolution validation

---

## 🏛️ Architecture

```
┌─────────────────── Streamlit Dashboard ───────────────────┐
│   Upload │ API Connector │ Data Builder │ AI Chat │ Charts │
└─────────────────────────┬─────────────────────────────────┘
                          │
     ┌────────────────────┼────────────────────┐
     │                    │                    │
 processor.py       ai_engine.py        analytics.py
 (clean/map/        (Gemini+OpenAI,     (profiling,
  normalize)         privacy guard)      charting)
     │                    │                    │
     └────────────────────┼────────────────────┘
                          │
              ┌───────────┼───────────┐
              │           │           │
         database.py  scheduler.py  mailer.py
         (SQLite+WAL,  (APScheduler, (SMTP,
          Fernet)       alerts)       HTML)
```

> Full architecture doc: [`ARCHITECTURE.md`](ARCHITECTURE.md)

---

## 🚀 Quick Start

### Prerequisites
- Python 3.10+
- A [Gemini API key](https://makersuite.google.com/app/apikey) (free) and/or [OpenAI API key](https://platform.openai.com/api-keys)

### Setup

```bash
# Clone
git clone https://github.com/YOUR_USERNAME/gnani-ai-agent.git
cd gnani-ai-agent

# Virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure secrets
cp .env.example .env
# Edit .env with your API keys

# Run
streamlit run app.py
```

### Environment Variables

```env
GEMINI_API_KEY=your_gemini_key
OPENAI_API_KEY=your_openai_key        # Optional fallback
SENDER_EMAIL=your@gmail.com           # For email reports
SENDER_APP_PASSWORD=xxxx_xxxx_xxxx    # Gmail App Password
FERNET_KEY=                           # Auto-generated if empty
```

---

## 📁 Project Structure

```
gnani_data_preprocessor/
├── app.py                    # Main dashboard + layout engine
├── ai_engine.py              # Dual-LLM orchestrator + rate limiter
├── database.py               # SQLite persistence + encryption
├── processor.py              # Data cleaning pipeline
├── analytics.py              # Profiling + Plotly chart factory
├── ui_components.py          # Widget renderers
├── scheduler.py              # Background task scheduler
├── transformation_learner.py # Reverse-engineer transformations
├── api_connector.py          # REST client + SSRF protection
├── mailer.py                 # Email dispatch (plain/HTML)
├── config.py                 # Centralized configuration
├── assets/
│   └── style.css             # Cyberpunk neon theme
├── requirements.txt
├── .env.example
├── ARCHITECTURE.md           # Detailed design document
└── README.md
```

---

## 🎯 Built For

**Build at Damco Challenge — Track B (Tech Lead)**

This project demonstrates:
- **Problem Identification**: Real pain point from working with operations teams
- **System Design**: Multi-component architecture with clear boundaries
- **Technical Depth**: Dual-LLM routing, Fernet encryption, SSRF protection, sliding-window rate limiting
- **Trade-off Awareness**: See [ARCHITECTURE.md](ARCHITECTURE.md) §3 for detailed decision rationale
- **Self-Awareness**: See [ARCHITECTURE.md](ARCHITECTURE.md) §4 for known failure modes and improvement backlog

---

## 📝 License

MIT License — see [LICENSE](LICENSE) for details.

---

*Built by Rohan • April 2026*
