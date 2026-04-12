"""
Gnani AI Agent — Email Mailer
==============================
Supports plain text reports, HTML reports with inline CSS,
and alert notification emails via Gmail SMTP.

Security: All user-supplied values are HTML-escaped before injection.
"""
import smtplib
import html
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
import os

from config import DEFAULT_SMTP_HOST, DEFAULT_SMTP_PORT

logger = logging.getLogger(__name__)


def _create_smtp_connection(sender_email, app_password,
                            host=DEFAULT_SMTP_HOST, port=DEFAULT_SMTP_PORT):
    """Create and return an authenticated SMTP connection."""
    server = smtplib.SMTP(host, port)
    server.starttls()
    server.login(sender_email, app_password)
    return server


def _sanitize(value: str) -> str:
    """HTML-escape user-supplied values to prevent XSS in email templates."""
    return html.escape(str(value)) if value else ""


# ── Plain text report (legacy compatibility) ────────────────

def send_report(receiver_email, subject, body, sender_email, app_password):
    """Send a simple plain-text email report."""
    if not sender_email or not app_password:
        return False, "Sender email and App Password not provided."

    try:
        msg = MIMEMultipart()
        msg['From'] = sender_email
        msg['To'] = receiver_email
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'plain'))

        server = _create_smtp_connection(sender_email, app_password)
        server.sendmail(sender_email, receiver_email, msg.as_string())
        server.quit()
        return True, "Email sent successfully."
    except Exception as e:
        logger.error(f"Failed to send plain report: {e}")
        return False, str(e)


# ── HTML report ──────────────────────────────────────────────

def send_html_report(receiver_email, subject, html_body, sender_email, app_password,
                     attachment_path=None):
    """
    Send a professional HTML email report.
    Optionally attach a file (e.g., Excel export).
    Note: html_body should already be sanitized by the caller, or use _sanitize().
    """
    if not sender_email or not app_password:
        return False, "Sender email and App Password not provided."

    try:
        msg = MIMEMultipart('alternative')
        msg['From'] = sender_email
        msg['To'] = receiver_email
        msg['Subject'] = subject

        # Wrap HTML body in a styled template
        styled_html = f"""
        <html>
        <head>
            <style>
                body {{ font-family: 'Segoe UI', Arial, sans-serif; background: #0e1117; color: #e0e0e0; padding: 20px; }}
                .container {{ max-width: 600px; margin: 0 auto; background: #1a1c23; border-radius: 12px; padding: 30px; border: 1px solid rgba(255,255,255,0.1); }}
                h2 {{ color: #4ba0ff; margin-top: 0; }}
                .metric {{ display: inline-block; background: #252830; padding: 15px 20px; border-radius: 8px; margin: 5px; text-align: center; }}
                .metric-value {{ font-size: 24px; font-weight: bold; color: #4ba0ff; }}
                .metric-label {{ font-size: 12px; color: #888; text-transform: uppercase; }}
                .footer {{ margin-top: 30px; padding-top: 20px; border-top: 1px solid #333; color: #666; font-size: 11px; }}
            </style>
        </head>
        <body>
            <div class="container">
                {html_body}
                <div class="footer">
                    Sent by Gnani AI Data Analytics Agent &bull; Automated Report
                </div>
            </div>
        </body>
        </html>
        """

        # Attach both plain text fallback and HTML
        plain_text = "This email requires an HTML-capable email client."
        msg.attach(MIMEText(plain_text, 'plain'))
        msg.attach(MIMEText(styled_html, 'html'))

        # Optional file attachment
        if attachment_path and os.path.exists(attachment_path):
            with open(attachment_path, 'rb') as f:
                part = MIMEBase('application', 'octet-stream')
                part.set_payload(f.read())
                encoders.encode_base64(part)
                part.add_header(
                    'Content-Disposition',
                    f'attachment; filename={os.path.basename(attachment_path)}'
                )
                msg.attach(part)

        server = _create_smtp_connection(sender_email, app_password)
        server.sendmail(sender_email, receiver_email, msg.as_string())
        server.quit()
        return True, "HTML report sent successfully."
    except Exception as e:
        logger.error(f"Failed to send HTML report: {e}")
        return False, str(e)


# ── Alert email ──────────────────────────────────────────────

def send_alert_email(receiver_email, alert_name, details, sender_email, app_password):
    """Send a styled alert notification email. User values are HTML-escaped."""
    if not sender_email or not app_password:
        return False, "Sender email and App Password not provided."

    # Sanitize user-controlled content
    safe_alert_name = _sanitize(alert_name)
    safe_details = _sanitize(details)

    html_body = f"""
    <h2>🚨 Alert Triggered: {safe_alert_name}</h2>
    <div style="background: #2a1a1a; border-left: 4px solid #ff4b4b; padding: 15px; border-radius: 8px; margin: 15px 0;">
        <pre style="color: #e0e0e0; white-space: pre-wrap; margin: 0;">{safe_details}</pre>
    </div>
    <p style="color: #888;">This alert was triggered by the Gnani AI Agent automated monitoring system.</p>
    """

    return send_html_report(
        receiver_email,
        f"🚨 Gnani Alert: {safe_alert_name}",
        html_body,
        sender_email,
        app_password,
    )


def build_processing_report_html(client_name: str, row_count: int, columns: list) -> str:
    """Build a sanitized HTML report body for data processing completion."""
    return f"""
    <h2>Data Processing Complete</h2>
    <p><strong>Client:</strong> {_sanitize(client_name)}</p>
    <p><strong>Rows processed:</strong> {int(row_count)}</p>
    <p><strong>Columns:</strong> {_sanitize(', '.join(str(c) for c in columns))}</p>
    """
