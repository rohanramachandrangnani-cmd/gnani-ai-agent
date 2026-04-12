"""
Gnani AI Agent — AI Engine
===========================
Dual-provider AI orchestrator: Gemini (primary) + OpenAI (fallback).
Provides NL questions, auto-insights, anomaly detection, column classification,
transformation suggestions, and summary reports.

Security: No raw PII data is ever sent to external LLMs.
Rate limiting: Enforces per-minute call limits to prevent quota burn.
"""
import os
import json
import time
import logging
from collections import deque

import pandas as pd

from config import (
    GEMINI_MODEL, OPENAI_MODEL,
    AI_RATE_LIMIT_PER_MINUTE, AI_RATE_LIMIT_WINDOW_SECONDS,
)

logger = logging.getLogger(__name__)


class RateLimiter:
    """Simple sliding-window rate limiter."""

    def __init__(self, max_calls: int, window_seconds: int):
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self._timestamps = deque()

    def check(self) -> bool:
        """Return True if a call is allowed, False if rate-limited."""
        now = time.time()
        # Remove timestamps outside the window
        while self._timestamps and self._timestamps[0] < now - self.window_seconds:
            self._timestamps.popleft()
        if len(self._timestamps) >= self.max_calls:
            return False
        self._timestamps.append(now)
        return True

    @property
    def seconds_until_available(self) -> float:
        if not self._timestamps:
            return 0
        oldest = self._timestamps[0]
        return max(0, self.window_seconds - (time.time() - oldest))


class GnaniAIEngine:
    """
    Orchestrates AI requests between Gemini (Primary) and OpenAI (Fallback).
    All data sent to LLMs is aggregated metadata only — never raw PII rows.
    """

    def __init__(self, gemini_key=None, openai_key=None):
        self.gemini_key = gemini_key or os.environ.get("GEMINI_API_KEY")
        self.openai_key = openai_key or os.environ.get("OPENAI_API_KEY")

        self._gemini_model = None
        self._openai_client = None
        self._rate_limiter = RateLimiter(
            AI_RATE_LIMIT_PER_MINUTE, AI_RATE_LIMIT_WINDOW_SECONDS
        )

        if self.gemini_key:
            try:
                import google.generativeai as genai
                genai.configure(api_key=self.gemini_key)
                self._gemini_model = genai.GenerativeModel(GEMINI_MODEL)
            except Exception as e:
                logger.warning(f"Failed to initialize Gemini: {e}")
                self._gemini_model = None

        if self.openai_key:
            try:
                import openai
                self._openai_client = openai.OpenAI(api_key=self.openai_key)
            except Exception as e:
                logger.warning(f"Failed to initialize OpenAI: {e}")
                self._openai_client = None

    # ── Properties ────────────────────────────────────────────

    @property
    def is_available(self) -> bool:
        return self._gemini_model is not None or self._openai_client is not None

    @property
    def active_provider(self) -> str:
        if self._gemini_model:
            return f"Gemini ({GEMINI_MODEL})"
        if self._openai_client:
            return f"OpenAI ({OPENAI_MODEL})"
        return "None"

    # ── Internal LLM router ──────────────────────────────────

    def _call_llm(self, prompt: str, require_json: bool = False) -> str:
        if not self.is_available:
            return "⚠️ No AI API key configured. Add a Gemini or OpenAI key in the sidebar."

        # Rate limiting check
        if not self._rate_limiter.check():
            wait = self._rate_limiter.seconds_until_available
            return (
                f"⚠️ Rate limit reached ({AI_RATE_LIMIT_PER_MINUTE} calls/min). "
                f"Please wait {wait:.0f} seconds before trying again."
            )

        # Try Gemini first
        if self._gemini_model:
            try:
                full_prompt = prompt
                if require_json:
                    full_prompt += "\n\nRespond EXACTLY and ONLY with valid JSON. No markdown fences."
                response = self._gemini_model.generate_content(full_prompt)
                return response.text
            except Exception as e:
                logger.error(f"Gemini API error: {e}")
                if not self._openai_client:
                    return f"Gemini Error: {e}"

        # Fallback to OpenAI
        if self._openai_client:
            try:
                sys_msg = "You are Gnani, an expert data analytics agent."
                if require_json:
                    sys_msg += " Return valid JSON only."
                messages = [
                    {"role": "system", "content": sys_msg},
                    {"role": "user", "content": prompt},
                ]
                kwargs = {"model": OPENAI_MODEL, "messages": messages}
                if require_json:
                    kwargs["response_format"] = {"type": "json_object"}
                resp = self._openai_client.chat.completions.create(**kwargs)
                return resp.choices[0].message.content
            except Exception as e:
                logger.error(f"OpenAI API error: {e}")
                return f"OpenAI Error: {e}"

        return "No AI provider available."

    @staticmethod
    def _strip_code_fences(text: str) -> str:
        """Remove ```json or ``` fences from LLM output."""
        t = text.strip()
        if t.startswith("```json"):
            t = t[7:]
        elif t.startswith("```"):
            t = t[3:]
        if t.endswith("```"):
            t = t[:-3]
        return t.strip()

    # ── Metadata extractor (privacy-safe) ────────────────────

    @staticmethod
    def _get_df_metadata(df: pd.DataFrame) -> str:
        """Build a statistical summary of the DataFrame — no raw rows sent to LLM."""
        lines = [
            f"Total Rows: {len(df)}",
            f"Total Columns: {len(df.columns)}",
            "",
            "Column Overview:",
        ]
        for col in df.columns:
            dtype = df[col].dtype
            nulls = int(df[col].isna().sum())
            unique = int(df[col].nunique())
            line = f"- {col} (Type: {dtype}, Nulls: {nulls}, Unique: {unique})"
            lines.append(line)

            if pd.api.types.is_numeric_dtype(df[col]):
                desc = df[col].describe()
                lines.append(
                    f"  Stats → Min: {desc['min']}, Max: {desc['max']}, "
                    f"Mean: {desc['mean']:.2f}, Std: {desc['std']:.2f}, "
                    f"Median: {desc['50%']}"
                )
            elif pd.api.types.is_object_dtype(df[col]) or pd.api.types.is_string_dtype(df[col]):
                if unique > 0 and unique <= 15:
                    top = df[col].value_counts().head(5).to_dict()
                    lines.append(f"  Top values: {top}")
        return "\n".join(lines)

    # ── Public API Methods ───────────────────────────────────

    def analyze_dataframe(self, df: pd.DataFrame, question: str) -> str:
        """Answer a natural language question about the data."""
        metadata = self._get_df_metadata(df)
        prompt = f"""You are analysing a dataset. Here is the schema and statistical summary:

{metadata}

The user asks: "{question}"

Answer precisely using the data summary above. If you cannot answer from the summary alone, explain what additional data is needed or provide the pandas code to compute the answer. Be professional and concise. Use markdown formatting."""
        return self._call_llm(prompt)

    def generate_insights(self, df: pd.DataFrame) -> str:
        """Auto-generate top business insights from the data."""
        metadata = self._get_df_metadata(df)
        prompt = f"""Act as an expert Data Analyst. Analyze this dataset summary:

{metadata}

Generate the top 5 most interesting business insights, trends, or anomalies.
For each insight, provide:
1. A clear title
2. A concise explanation (1-2 sentences)
3. Whether it's a 🟢 positive, 🟡 neutral, or 🔴 concern

Format as a clean markdown list. Be specific and data-driven."""
        return self._call_llm(prompt)

    def detect_anomalies(self, df: pd.DataFrame) -> str:
        """Detect statistical anomalies and flag data quality issues."""
        metadata = self._get_df_metadata(df)

        # Also compute local anomaly stats
        anomaly_notes = []
        for col in df.select_dtypes(include='number').columns:
            q1 = df[col].quantile(0.25)
            q3 = df[col].quantile(0.75)
            iqr = q3 - q1
            outlier_count = int(((df[col] < q1 - 1.5 * iqr) | (df[col] > q3 + 1.5 * iqr)).sum())
            if outlier_count > 0:
                anomaly_notes.append(f"- Column '{col}': {outlier_count} statistical outliers (IQR method)")

        local_stats = "\n".join(anomaly_notes) if anomaly_notes else "No statistical outliers detected."

        prompt = f"""You are a data quality auditor. Analyze this dataset:

{metadata}

Local statistical anomaly scan results:
{local_stats}

Provide a comprehensive anomaly report covering:
1. **Data Quality Issues** (nulls, duplicates, type mismatches)
2. **Statistical Outliers** (explain the outliers found above)
3. **Business Logic Anomalies** (values that seem wrong contextually)
4. **Recommendations** (how to fix each issue)

Use markdown with headers and be specific."""
        return self._call_llm(prompt)

    def suggest_transformations(self, df: pd.DataFrame) -> str:
        """Suggest data cleaning and transformation steps."""
        metadata = self._get_df_metadata(df)
        prompt = f"""You are a data engineering expert. Analyze this dataset:

{metadata}

Suggest the most impactful data transformations and cleaning steps, including:
1. Columns that need type conversion (e.g., strings to dates)
2. Phone number normalization rules
3. Date standardization (detect formats)
4. Handling of nulls (drop vs fill strategies per column)
5. Derived columns that could add value
6. Deduplication strategy

Provide specific, actionable recommendations in markdown format."""
        return self._call_llm(prompt)

    def generate_summary_report(self, df: pd.DataFrame, client_name: str) -> str:
        """Generate a full executive summary report."""
        metadata = self._get_df_metadata(df)
        prompt = f"""Generate an executive data summary report for client "{client_name}".

Dataset Summary:
{metadata}

Create a professional report with these sections:
1. **Executive Summary** — 2-3 sentence overview
2. **Key Metrics** — Important numbers at a glance
3. **Data Quality Assessment** — Completeness, accuracy
4. **Top Insights** — 3-5 most important findings
5. **Risks & Concerns** — Any red flags
6. **Recommendations** — Next steps

Format in clean markdown. Be data-driven and professional."""
        return self._call_llm(prompt)

    def classify_columns(self, df: pd.DataFrame) -> str:
        """
        AI-classify column semantic types.
        PRIVACY: Only column names and dtypes are sent — NO sample data values.
        """
        # Build metadata-only description (no PII)
        col_info = {}
        for col in df.columns:
            dtype = str(df[col].dtype)
            nulls = int(df[col].isna().sum())
            unique = int(df[col].nunique())
            info = {"dtype": dtype, "null_count": nulls, "unique_values": unique}

            # Add safe statistical metadata only (no raw values)
            if pd.api.types.is_numeric_dtype(df[col]):
                desc = df[col].describe()
                info["min"] = float(desc.get("min", 0))
                info["max"] = float(desc.get("max", 0))
                info["mean"] = round(float(desc.get("mean", 0)), 2)
            elif pd.api.types.is_object_dtype(df[col]):
                # Send value lengths, not values themselves
                non_null = df[col].dropna()
                if len(non_null) > 0:
                    lengths = non_null.astype(str).str.len()
                    info["avg_length"] = round(float(lengths.mean()), 1)
                    info["min_length"] = int(lengths.min())
                    info["max_length"] = int(lengths.max())

            col_info[col] = info

        prompt = f"""Analyze these column names and metadata from a dataset:

{json.dumps(col_info, indent=2)}

For EACH column, classify its semantic type from this list:
- date, phone, email, currency/amount, name, id/reference, address, categorical, numeric, text, boolean

Use the column names, data types, and statistical patterns to infer types.
Return a JSON object mapping column name → type string. Return ONLY valid JSON."""
        result = self._call_llm(prompt, require_json=True)
        cleaned = self._strip_code_fences(result)
        try:
            parsed = json.loads(cleaned)
            return json.dumps(parsed, indent=2)
        except json.JSONDecodeError:
            return cleaned
