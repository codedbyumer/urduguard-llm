"""Tiny SQLite logger for /check requests, so the dashboard has real data
to show instead of being a static mockup. Not meant to scale past a demo -
swap for Postgres if this ever needs to survive real traffic (noted in
README limitations).
"""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "results" / "requests.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    input_type TEXT NOT NULL,
    script TEXT NOT NULL,
    risk_score REAL NOT NULL,
    blocked INTEGER NOT NULL,
    threshold REAL NOT NULL,
    extracted_text TEXT,
    ocr_available INTEGER,
    ocr_confidence REAL
);
"""


def get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute(SCHEMA)
    return conn


def log_check(conn: sqlite3.Connection, result: dict) -> None:
    conn.execute(
        """INSERT INTO checks
           (ts, input_type, script, risk_score, blocked, threshold,
            extracted_text, ocr_available, ocr_confidence)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            time.time(),
            result.get("input_type"),
            result.get("script"),
            result.get("risk_score"),
            int(bool(result.get("blocked"))),
            result.get("threshold"),
            (result.get("extracted_text") or "")[:500],
            None if result.get("ocr_available") is None else int(bool(result.get("ocr_available"))),
            result.get("ocr_confidence"),
        ),
    )
    conn.commit()


def stats(conn: sqlite3.Connection) -> dict:
    cur = conn.execute("SELECT COUNT(*), SUM(blocked) FROM checks")
    total, blocked = cur.fetchone()
    total = total or 0
    blocked = blocked or 0

    by_script = dict(
        conn.execute(
            "SELECT script, COUNT(*) FROM checks GROUP BY script"
        ).fetchall()
    )
    by_type = dict(
        conn.execute(
            "SELECT input_type, COUNT(*) FROM checks GROUP BY input_type"
        ).fetchall()
    )
    blocked_by_script = dict(
        conn.execute(
            "SELECT script, COUNT(*) FROM checks WHERE blocked=1 GROUP BY script"
        ).fetchall()
    )

    return {
        "total_requests": total,
        "total_blocked": blocked,
        "block_rate": round(blocked / total, 4) if total else 0.0,
        "by_script": by_script,
        "by_input_type": by_type,
        "blocked_by_script": blocked_by_script,
    }


def recent(conn: sqlite3.Connection, limit: int = 20) -> list[dict]:
    cur = conn.execute(
        """SELECT ts, input_type, script, risk_score, blocked, threshold, extracted_text
           FROM checks ORDER BY id DESC LIMIT ?""",
        (limit,),
    )
    cols = ["ts", "input_type", "script", "risk_score", "blocked", "threshold", "extracted_text"]
    return [dict(zip(cols, row)) for row in cur.fetchall()]
