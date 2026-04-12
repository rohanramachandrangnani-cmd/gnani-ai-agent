"""
Gnani AI Agent — Data Processor
=================================
Column mapping, phone normalization, date standardization,
and export utilities.
"""
import pandas as pd
import re
import logging
from io import BytesIO

logger = logging.getLogger(__name__)


def clean_phone_number(val, country_code='91'):
    """
    Strips non-numeric characters and extracts a standard 10-digit number.
    Handles Indian (+91) numbers by default.

    Returns the cleaned number or the original value if it doesn't look like a phone.
    """
    if pd.isna(val):
        return val
    s = str(val).strip()

    # Remove all non-digits
    digits = re.sub(r'\D', '', s)

    if not digits:
        return val  # No digits at all — return as-is

    # Remove leading country code if present
    if country_code and digits.startswith(country_code) and len(digits) == len(country_code) + 10:
        digits = digits[len(country_code):]

    # Validate: must be exactly 10 digits after cleaning
    if len(digits) == 10:
        return digits

    # If between 10-15 digits, try last 10 as a heuristic
    if 10 < len(digits) <= 15:
        last_10 = digits[-10:]
        logger.debug(f"Phone heuristic: '{val}' → last 10 digits: {last_10}")
        return last_10

    # Too short or too long to be a valid phone number — return original
    logger.debug(f"Phone cleaning skipped for '{val}' ({len(digits)} digits)")
    return digits if len(digits) >= 7 else val


def process_dataframe(df, mapping, schema_columns, paid_flag_enabled=False):
    """
    df: input raw dataframe
    mapping: dict of {raw_column_name: target_metadata_column_name}
    schema_columns: list of all required targets
    paid_flag_enabled: bool, if true we automatically set a paid flag

    Returns: (processed_df, warnings_list)
    """
    out_df = pd.DataFrame()
    warnings = []

    # Iterate through the columns we want in the final output
    for target_col in schema_columns:
        # Find which raw column maps to this target column
        raw_col = next((k for k, v in mapping.items() if v == target_col), None)

        if raw_col and raw_col in df.columns:
            series = df[raw_col].copy()

            target_lower = target_col.lower()
            # Heuristics based on common target column names
            if "phone" in target_lower or "mobile" in target_lower or "contact" in target_lower:
                series = series.apply(clean_phone_number)
            elif "date" in target_lower:
                # Convert to datetime, then format
                original_non_null = series.notna().sum()
                series = pd.to_datetime(series, errors='coerce')
                converted_non_null = series.notna().sum()

                # Warn about data loss from coercion
                lost = original_non_null - converted_non_null
                if lost > 0:
                    pct = round(lost / max(original_non_null, 1) * 100, 1)
                    warn_msg = (
                        f"⚠️ Column '{target_col}': {lost} values ({pct}%) could not be "
                        f"parsed as dates and were set to null."
                    )
                    warnings.append(warn_msg)
                    logger.warning(warn_msg)

                series = series.dt.strftime('%d/%m/%Y')

            out_df[target_col] = series
        else:
            # If a target column wasn't mapped, create it as empty/NaN
            out_df[target_col] = pd.NA

    if paid_flag_enabled:
        out_df['Paid Flag'] = 'Yes'

    return out_df, warnings


def to_excel_bytes(df):
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='Cleaned Data')
    output.seek(0)
    return output.getvalue()


def to_csv_bytes(df):
    return df.to_csv(index=False).encode('utf-8')
