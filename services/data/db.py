"""
SQLite access layer for TalkMarket.

Responsibilities:
- connect / disconnect
- schema introspection for LLM prompts
- SQL validation for safety
- query execution with limits and safe errors
"""

from __future__ import annotations

import logging
import os
import re
import sqlite3
from typing import Any

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover
    load_dotenv = None

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))

_FORBIDDEN = {
    "drop",
    "delete",
    "insert",
    "update",
    "alter",
    "create",
    "attach",
    "pragma",
}


def _load_env():
    if load_dotenv:
        load_dotenv(os.path.join(ROOT_DIR, ".env"))
        return
    env_path = os.path.join(ROOT_DIR, ".env")
    if not os.path.exists(env_path):
        return
    try:
        with open(env_path, "r", encoding="utf-8") as handle:
            for line in handle:
                raw = line.strip()
                if not raw or raw.startswith("#") or "=" not in raw:
                    continue
                key, value = raw.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    except Exception:
        return


_load_env()
logger = logging.getLogger("talkmarket.db")


def _get_db_path() -> str | None:
    value = os.getenv("DB_PATH", "").strip()
    if not value:
        return None
    if os.path.isabs(value):
        return value
    return os.path.join(ROOT_DIR, value)


def connect() -> sqlite3.Connection:
    db_path = _get_db_path()
    if not db_path:
        raise ValueError("DB_PATH is not configured.")
    conn = sqlite3.connect(db_path, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def disconnect(conn: sqlite3.Connection | None) -> None:
    if not conn:
        return
    try:
        conn.close()
    except Exception:
        return


def _detect_date_column(columns: list[str]) -> str | None:
    if "date" in columns:
        return "date"
    if "bhavcopy_date" in columns:
        return "bhavcopy_date"
    for col in columns:
        if "date" in col:
            return col
    return None


def get_schema_string() -> str:
    db_path = _get_db_path()
    if not db_path:
        return "Database not configured."

    if not os.path.exists(db_path):
        return "Database not found. Run migration to create it."

    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("PRAGMA table_info(stocks)")
        rows = cur.fetchall()
        if not rows:
            return "Table 'stocks' not found in database."

        columns = [row["name"] for row in rows]
        column_defs = ", ".join(f"{row['name']} ({row['type']})" for row in rows)

        date_col = _detect_date_column(columns)

        cur.execute("SELECT COUNT(*) AS count FROM stocks")
        row_count = cur.fetchone()["count"]

        min_date = max_date = None
        if date_col:
            cur.execute(f'SELECT MIN("{date_col}") AS min_date, MAX("{date_col}") AS max_date FROM stocks')
            date_row = cur.fetchone()
            min_date = date_row["min_date"]
            max_date = date_row["max_date"]

        cur.execute("SELECT DISTINCT symbol FROM stocks ORDER BY symbol")
        symbols = [r["symbol"] for r in cur.fetchall() if r["symbol"]]

        lines = []
        lines.append("Table: stocks")
        lines.append(f"Columns: {column_defs}")
        lines.append(f"Row count: {row_count}")
        if date_col:
            lines.append(f"Date range ({date_col}): {min_date} to {max_date}")
        lines.append(f"Symbols ({len(symbols)}): {', '.join(symbols)}")
        return "\n".join(lines)
    finally:
        disconnect(conn)


def validate_sql(sql: str) -> tuple[bool, str]:
    if not sql or not sql.strip():
        return False, "Empty SQL query."

    text = sql.strip()
    lower = text.lower()

    for keyword in _FORBIDDEN:
        if re.search(rf"\b{re.escape(keyword)}\b", lower):
            return False, f"Statement contains forbidden keyword: {keyword}."

    if not re.match(r"^select\b", lower):
        return False, "Only SELECT statements are allowed."

    if ";" in text:
        if text.count(";") > 1:
            return False, "Multiple statements are not allowed."
        if not text.rstrip().endswith(";"):
            return False, "Semicolons are only allowed at the end of the statement."

    return True, ""


def _has_limit(sql: str) -> bool:
    return re.search(r"\blimit\s+\d+", sql, flags=re.IGNORECASE) is not None


def execute_query(sql: str) -> tuple[list[dict[str, Any]], str]:
    valid, reason = validate_sql(sql)
    if not valid:
        return [], reason

    text = sql.strip()
    if text.endswith(";"):
        text = text[:-1].strip()

    if not _has_limit(text):
        text = f"{text} LIMIT 100"

    db_path = _get_db_path()
    if not db_path:
        return [], "Database not configured."
    if not os.path.exists(db_path):
        return [], "Database not found. Run migration to create it."

    conn = None
    try:
        conn = connect()
        cur = conn.cursor()
        cur.execute(text)
        rows = cur.fetchall()
        results = [dict(row) for row in rows]
        return results, ""
    except Exception:
        logger.exception("Query failed.")
        return [], "Query failed."
    finally:
        disconnect(conn)
