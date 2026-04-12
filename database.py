"""
Gnani AI Agent — Database Layer
================================
SQLite-backed persistence for schemas, mappings, API endpoints,
alert rules, insight logs, task history, and learned rules.

Security: auth_value fields are encrypted at rest using Fernet.
Reliability: WAL mode + busy_timeout for concurrent access.
"""
import sqlite3
import json
import os
import logging
from datetime import datetime

from config import DB_PATH, FERNET_KEY

logger = logging.getLogger(__name__)

# ── Encryption helpers ───────────────────────────────────────

_fernet = None


def _get_fernet():
    """Lazy-init Fernet cipher for encrypting credentials at rest."""
    global _fernet
    if _fernet is not None:
        return _fernet

    key = FERNET_KEY
    if not key:
        # Auto-generate and warn — in production, set FERNET_KEY in .env
        from cryptography.fernet import Fernet
        key = Fernet.generate_key().decode()
        logger.warning(
            "FERNET_KEY not set in .env — using auto-generated key. "
            "Encrypted data will be unreadable after restart. "
            "Generate a persistent key: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
        )

    from cryptography.fernet import Fernet
    _fernet = Fernet(key.encode() if isinstance(key, str) else key)
    return _fernet


def encrypt_value(plaintext: str) -> str:
    """Encrypt a string for storage."""
    if not plaintext:
        return ""
    try:
        f = _get_fernet()
        return f.encrypt(plaintext.encode()).decode()
    except Exception as e:
        logger.error(f"Encryption failed: {e}")
        return plaintext  # Fallback to plaintext if encryption fails


def decrypt_value(ciphertext: str) -> str:
    """Decrypt a stored string."""
    if not ciphertext:
        return ""
    try:
        f = _get_fernet()
        return f.decrypt(ciphertext.encode()).decode()
    except Exception as e:
        # May be plaintext from before encryption was added
        logger.debug(f"Decryption failed (may be legacy plaintext): {e}")
        return ciphertext


# ── Connection management ────────────────────────────────────

def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


# ── Initialization (guarded — runs only once) ────────────────

_db_initialized = False


def init_db():
    global _db_initialized
    if _db_initialized:
        return

    with get_connection() as conn:
        c = conn.cursor()

        # Client schemas
        c.execute('''
            CREATE TABLE IF NOT EXISTS schemas (
                client_name TEXT PRIMARY KEY,
                columns_json TEXT
            )
        ''')

        # Learned column mappings
        c.execute('''
            CREATE TABLE IF NOT EXISTS saved_mappings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_name TEXT,
                original_column TEXT,
                target_column TEXT,
                UNIQUE(client_name, original_column)
            )
        ''')

        # API endpoint configurations
        c.execute('''
            CREATE TABLE IF NOT EXISTS api_endpoints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE,
                url TEXT,
                method TEXT DEFAULT 'GET',
                headers_json TEXT,
                params_json TEXT,
                auth_type TEXT,
                auth_value_encrypted TEXT,
                json_path TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Alert rules
        c.execute('''
            CREATE TABLE IF NOT EXISTS alert_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                client_name TEXT,
                condition_json TEXT,
                recipients TEXT,
                schedule TEXT,
                is_active INTEGER DEFAULT 1,
                last_triggered TIMESTAMP
            )
        ''')

        # Insight history / audit log
        c.execute('''
            CREATE TABLE IF NOT EXISTS insight_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_name TEXT,
                insight_type TEXT,
                content TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Scheduled task history
        c.execute('''
            CREATE TABLE IF NOT EXISTS task_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_name TEXT,
                status TEXT,
                result TEXT,
                executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Learned transformation rules
        c.execute('''
            CREATE TABLE IF NOT EXISTS learned_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_name TEXT,
                rule_type TEXT,
                rule_logic TEXT,
                confidence REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # User Layouts
        c.execute('''
            CREATE TABLE IF NOT EXISTS user_layouts (
                client_name TEXT PRIMARY KEY,
                layout_json TEXT,
                theme_json TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # ── Migration: rename auth_value → auth_value_encrypted if needed
        try:
            c.execute("SELECT auth_value FROM api_endpoints LIMIT 1")
            # Old column exists — migrate
            c.execute("ALTER TABLE api_endpoints RENAME COLUMN auth_value TO auth_value_encrypted")
            logger.info("Migrated auth_value → auth_value_encrypted")
        except sqlite3.OperationalError:
            pass  # Already migrated or fresh DB

        conn.commit()

    _db_initialized = True
    logger.info("Database initialized")


# ── Schema CRUD ──────────────────────────────────────────────

def save_schema(client_name, columns_list):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute(
            'INSERT OR REPLACE INTO schemas (client_name, columns_json) VALUES (?, ?)',
            (client_name, json.dumps(columns_list))
        )
        conn.commit()


def get_schemas():
    with get_connection() as conn:
        c = conn.cursor()
        c.execute('SELECT client_name, columns_json FROM schemas')
        rows = c.fetchall()
    return {row['client_name']: json.loads(row['columns_json']) for row in rows}


def get_schema(client_name):
    schemas = get_schemas()
    return schemas.get(client_name, [])


# ── Mapping CRUD ─────────────────────────────────────────────

def save_mapping(client_name, original, target):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute(
            'INSERT OR REPLACE INTO saved_mappings (client_name, original_column, target_column) VALUES (?, ?, ?)',
            (client_name, original, target)
        )
        conn.commit()


def get_saved_mappings(client_name):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute('SELECT original_column, target_column FROM saved_mappings WHERE client_name = ?', (client_name,))
        rows = c.fetchall()
    return {row['original_column']: row['target_column'] for row in rows}


def clear_mappings(client_name):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute('DELETE FROM saved_mappings WHERE client_name = ?', (client_name,))
        conn.commit()


# ── API Endpoints CRUD ───────────────────────────────────────

def save_api_endpoint(name, url, method='GET', headers=None, params=None,
                      auth_type=None, auth_value=None, json_path=None):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute('''
            INSERT OR REPLACE INTO api_endpoints
            (name, url, method, headers_json, params_json, auth_type, auth_value_encrypted, json_path)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            name, url, method,
            json.dumps(headers or {}),
            json.dumps(params or {}),
            auth_type or '',
            encrypt_value(auth_value or ''),
            json_path or ''
        ))
        conn.commit()


def get_api_endpoints():
    with get_connection() as conn:
        c = conn.cursor()
        c.execute('SELECT * FROM api_endpoints ORDER BY created_at DESC')
        rows = c.fetchall()
    result = []
    for r in rows:
        result.append({
            'id': r['id'],
            'name': r['name'],
            'url': r['url'],
            'method': r['method'],
            'headers': json.loads(r['headers_json']) if r['headers_json'] else {},
            'params': json.loads(r['params_json']) if r['params_json'] else {},
            'auth_type': r['auth_type'],
            'auth_value': decrypt_value(r['auth_value_encrypted']),
            'json_path': r['json_path'],
        })
    return result


def delete_api_endpoint(endpoint_id):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute('DELETE FROM api_endpoints WHERE id = ?', (endpoint_id,))
        conn.commit()


# ── Alert Rules CRUD ─────────────────────────────────────────

def save_alert_rule(name, client_name, condition, recipients, schedule):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute('''
            INSERT INTO alert_rules (name, client_name, condition_json, recipients, schedule)
            VALUES (?, ?, ?, ?, ?)
        ''', (name, client_name, json.dumps(condition), recipients, schedule))
        conn.commit()


def get_alert_rules(active_only=False):
    with get_connection() as conn:
        c = conn.cursor()
        query = 'SELECT * FROM alert_rules'
        if active_only:
            query += ' WHERE is_active = 1'
        query += ' ORDER BY id DESC'
        c.execute(query)
        rows = c.fetchall()
    result = []
    for r in rows:
        result.append({
            'id': r['id'],
            'name': r['name'],
            'client_name': r['client_name'],
            'condition': json.loads(r['condition_json']) if r['condition_json'] else {},
            'recipients': r['recipients'],
            'schedule': r['schedule'],
            'is_active': bool(r['is_active']),
            'last_triggered': r['last_triggered'],
        })
    return result


def delete_alert_rule(rule_id):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute('DELETE FROM alert_rules WHERE id = ?', (rule_id,))
        conn.commit()


def toggle_alert_rule(rule_id, is_active):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute('UPDATE alert_rules SET is_active = ? WHERE id = ?', (int(is_active), rule_id))
        conn.commit()


def update_alert_last_triggered(rule_id):
    """Update the last_triggered timestamp for an alert rule."""
    with get_connection() as conn:
        c = conn.cursor()
        c.execute(
            'UPDATE alert_rules SET last_triggered = ? WHERE id = ?',
            (datetime.now().isoformat(), rule_id)
        )
        conn.commit()


# ── Insight Log ──────────────────────────────────────────────

def log_insight(client_name, insight_type, content):
    """Save an insight to the audit log."""
    if not isinstance(content, str):
        content = json.dumps(content, default=str)
    with get_connection() as conn:
        c = conn.cursor()
        c.execute(
            'INSERT INTO insight_log (client_name, insight_type, content) VALUES (?, ?, ?)',
            (client_name, insight_type, content)
        )
        conn.commit()


def get_insight_history(client_name=None, limit=50):
    with get_connection() as conn:
        c = conn.cursor()
        if client_name:
            c.execute(
                'SELECT * FROM insight_log WHERE client_name = ? ORDER BY created_at DESC LIMIT ?',
                (client_name, limit)
            )
        else:
            c.execute('SELECT * FROM insight_log ORDER BY created_at DESC LIMIT ?', (limit,))
        rows = c.fetchall()
    return [
        {
            'id': r['id'],
            'client_name': r['client_name'],
            'type': r['insight_type'],
            'content': r['content'],
            'created_at': r['created_at'],
        }
        for r in rows
    ]


# ── Task History ─────────────────────────────────────────────

def log_task(task_name, status, result=''):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute(
            'INSERT INTO task_history (task_name, status, result) VALUES (?, ?, ?)',
            (task_name, status, result)
        )
        conn.commit()


def get_task_history(limit=50):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute('SELECT * FROM task_history ORDER BY executed_at DESC LIMIT ?', (limit,))
        rows = c.fetchall()
    return [
        {
            'id': r['id'],
            'task_name': r['task_name'],
            'status': r['status'],
            'result': r['result'],
            'executed_at': r['executed_at'],
        }
        for r in rows
    ]


# ── Learned Rules ────────────────────────────────────────────

def save_learned_rule(client_name, rule_type, rule_logic, confidence=1.0):
    if not isinstance(rule_logic, str):
        rule_logic = json.dumps(rule_logic)
    with get_connection() as conn:
        c = conn.cursor()
        c.execute(
            'INSERT INTO learned_rules (client_name, rule_type, rule_logic, confidence) VALUES (?, ?, ?, ?)',
            (client_name, rule_type, rule_logic, confidence)
        )
        conn.commit()


def get_learned_rules(client_name):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute('SELECT * FROM learned_rules WHERE client_name = ? ORDER BY created_at DESC', (client_name,))
        rows = c.fetchall()
    return [
        {
            'id': r['id'],
            'rule_type': r['rule_type'],
            'rule_logic': r['rule_logic'],
            'confidence': r['confidence'],
            'created_at': r['created_at'],
        }
        for r in rows
    ]


# ── User Layouts ─────────────────────────────────────────────

def save_user_layout(client_name, layout_data, theme_data):
    if not isinstance(layout_data, str):
        layout_data = json.dumps(layout_data)
    if not isinstance(theme_data, str):
        theme_data = json.dumps(theme_data)
    
    with get_connection() as conn:
        c = conn.cursor()
        c.execute('''
            INSERT OR REPLACE INTO user_layouts (client_name, layout_json, theme_json, updated_at) 
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
        ''', (client_name, layout_data, theme_data))
        conn.commit()


def get_user_layout(client_name):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute('SELECT layout_json, theme_json FROM user_layouts WHERE client_name = ?', (client_name,))
        row = c.fetchone()
        
    if row:
        return {
            'layout': json.loads(row['layout_json']) if row['layout_json'] else [],
            'theme': json.loads(row['theme_json']) if row['theme_json'] else {}
        }
    return {'layout': [], 'theme': {}}


# Initialize on first use (not on import)
# Call init_db() explicitly from app.py startup
