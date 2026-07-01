import sqlite3
import os
from datetime import datetime, timezone

DB_PATH = os.environ.get("AUDIT_DB", "audit.db")


def _conn():
    return sqlite3.connect(DB_PATH)


def init_db():
    with _conn() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                content_id        TEXT NOT NULL,
                creator_id        TEXT,
                timestamp         TEXT NOT NULL,
                attribution       TEXT,
                confidence        REAL,
                llm_score         REAL,
                style_score       REAL,
                status            TEXT DEFAULT 'classified',
                appeal_reasoning  TEXT,
                appeal_timestamp  TEXT
            )
        """)
        con.commit()


def log_submission(content_id, creator_id, attribution, confidence, llm_score, style_score):
    ts = datetime.now(timezone.utc).isoformat()
    with _conn() as con:
        con.execute(
            """INSERT INTO audit_log
               (content_id, creator_id, timestamp, attribution, confidence, llm_score, style_score, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'classified')""",
            (content_id, creator_id, ts, attribution, confidence, llm_score, style_score),
        )
        con.commit()


def log_appeal(content_id, appeal_reasoning):
    ts = datetime.now(timezone.utc).isoformat()
    with _conn() as con:
        con.execute(
            """UPDATE audit_log
               SET status = 'under_review',
                   appeal_reasoning = ?,
                   appeal_timestamp = ?
               WHERE content_id = ?""",
            (appeal_reasoning, ts, content_id),
        )
        con.commit()
    return ts


def get_recent(n=20):
    with _conn() as con:
        con.row_factory = sqlite3.Row
        rows = con.execute(
            "SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT ?", (n,)
        ).fetchall()
    return [dict(r) for r in rows]


def get_by_content_id(content_id):
    with _conn() as con:
        con.row_factory = sqlite3.Row
        row = con.execute(
            "SELECT * FROM audit_log WHERE content_id = ?", (content_id,)
        ).fetchone()
    return dict(row) if row else None
