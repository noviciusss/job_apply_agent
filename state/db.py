import sqlite3
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), 'jobs.db')

def get_db_connection():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create processed_emails table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS processed_emails (
            message_id TEXT PRIMARY KEY,
            processed_at TEXT NOT NULL
        )
    ''')
    
    # Create processed_links table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS processed_links (
            url TEXT PRIMARY KEY,
            platform TEXT NOT NULL,
            status TEXT NOT NULL,   -- 'applied', 'skipped', 'failed', 'manual_required'
            processed_at TEXT NOT NULL
        )
    ''')
    
    conn.commit()
    conn.close()

def is_email_processed(message_id: str) -> bool:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT 1 FROM processed_emails WHERE message_id = ?', (message_id,))
    row = cursor.fetchone()
    conn.close()
    return row is not None

def mark_email_processed(message_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        'INSERT OR REPLACE INTO processed_emails (message_id, processed_at) VALUES (?, ?)',
        (message_id, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

def is_link_processed(url: str) -> bool:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT 1 FROM processed_links WHERE url = ?', (url,))
    row = cursor.fetchone()
    conn.close()
    return row is not None

def get_link_status(url: str) -> str:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT status FROM processed_links WHERE url = ?', (url,))
    row = cursor.fetchone()
    conn.close()
    return row['status'] if row else None

def mark_link_processed(url: str, platform: str, status: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        'INSERT OR REPLACE INTO processed_links (url, platform, status, processed_at) VALUES (?, ?, ?, ?)',
        (url, platform, status, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

# Automatically initialize DB when imported
try:
    init_db()
except Exception as e:
    print(f"CRITICAL ERROR: Failed to initialize database at {DB_PATH}: {e}")
    print("Please check directory write permissions.")
