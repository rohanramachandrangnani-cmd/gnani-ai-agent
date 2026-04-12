"""
Gnani AI Data Analytics Agent — Centralized Configuration
==========================================================
All constants, defaults, version info, and environment config live here.
Loads .env file for secrets using python-dotenv.
"""

import os
from dotenv import load_dotenv

# Load environment variables from .env file (if it exists)
load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))

# ── Version ──────────────────────────────────────────────
APP_VERSION = "2.1.0"
APP_NAME = "Gnani AI Agent"
APP_TAGLINE = "Intelligent Data Analytics & Automation Platform"

# ── Database ─────────────────────────────────────────────
DB_PATH = os.path.join(os.path.dirname(__file__), "gnani_data.db")

# ── Defaults ─────────────────────────────────────────────
DEFAULT_FUZZY_THRESHOLD = 75
MAX_UPLOAD_SIZE_MB = 200
MAX_UPLOAD_ROWS = 500_000  # Safety limit to prevent OOM
SUPPORTED_FILE_TYPES = ["csv", "xls", "xlsx", "json"]

# ── AI Providers ─────────────────────────────────────────
GEMINI_MODEL = "gemini-2.5-flash"
OPENAI_MODEL = "gpt-4o-mini"

# ── Secrets from environment ─────────────────────────────
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
SENDER_EMAIL = os.environ.get("SENDER_EMAIL", "")
SENDER_APP_PASSWORD = os.environ.get("SENDER_APP_PASSWORD", "")
FERNET_KEY = os.environ.get("FERNET_KEY", "")

# ── Email ────────────────────────────────────────────────
DEFAULT_SMTP_HOST = "smtp.gmail.com"
DEFAULT_SMTP_PORT = 587

# ── API Connector ────────────────────────────────────────
API_TIMEOUT_SECONDS = 30
MAX_PAGINATION_PAGES = 50

# ── Rate Limiting ────────────────────────────────────────
AI_RATE_LIMIT_PER_MINUTE = 15
AI_RATE_LIMIT_WINDOW_SECONDS = 60

# ── Scheduler ────────────────────────────────────────────
SCHEDULER_CHECK_INTERVAL_SECONDS = 60

# ── Column Type Keywords (for auto-classification) ───────
PHONE_KEYWORDS = ["phone", "mobile", "contact", "cell", "tel", "whatsapp"]
DATE_KEYWORDS = ["date", "dob", "birthday", "due_date", "created", "updated", "timestamp"]
AMOUNT_KEYWORDS = ["amount", "price", "cost", "fee", "salary", "payment", "balance", "due", "emi", "total"]
NAME_KEYWORDS = ["name", "customer", "client", "person", "borrower", "applicant"]
EMAIL_KEYWORDS = ["email", "mail", "e-mail"]
ID_KEYWORDS = ["id", "account", "loan", "number", "ref", "reference", "code"]

# ── Transformation Learner ───────────────────────────────
SIMILARITY_THRESHOLD = 0.6  # For matching input cols to output cols
MIN_PATTERN_CONFIDENCE = 0.7  # Minimum confidence to suggest a rule

# ── SSRF Protection — Blocked IP Ranges ──────────────────
BLOCKED_IP_PREFIXES = [
    "127.", "10.", "172.16.", "172.17.", "172.18.", "172.19.",
    "172.20.", "172.21.", "172.22.", "172.23.", "172.24.", "172.25.",
    "172.26.", "172.27.", "172.28.", "172.29.", "172.30.", "172.31.",
    "192.168.", "169.254.", "0.", "100.64.",
]
BLOCKED_HOSTNAMES = ["localhost", "metadata.google.internal", "metadata"]
