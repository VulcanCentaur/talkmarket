#!/usr/bin/env python3
"""
CSV -> SQLite migration for TalkMarket.

Usage:
  python scripts/migrate_csv_to_db.py

Environment:
  CSV_PATH - path to input CSV (required)
  DB_PATH  - path to output SQLite DB (required)
"""

from __future__ import annotations

import csv
import os
import re
import sqlite3
import sys
from datetime import datetime
from typing import Iterable

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover - optional dependency
    load_dotenv = None

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

DATE_FORMATS = ["%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y"]


def _load_env():
    if load_dotenv:
        load_dotenv(os.path.join(ROOT_DIR, ".env"))
        return

    # Fallback: lightweight .env parser (only KEY=VALUE, ignores comments)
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


def _normalize_header(header: str) -> str:
    value = (header or "").strip().lower()
    value = re.sub(r"\s+", "_", value)
    return value


def _make_unique(headers: Iterable[str]) -> list[str]:
    seen: dict[str, int] = {}
    unique = []
    for h in headers:
        base = h
        if base not in seen:
            seen[base] = 1
            unique.append(base)
            continue
        seen[base] += 1
        unique.append(f"{base}_{seen[base]}")
    return unique


def _parse_date(value: str):
    if not value:
        return None
    value = value.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date()
        except Exception:
            continue
    return None


def _parse_float(value: str):
    if value is None:
        return None
    s = str(value).replace(",", "").strip()
    if not s:
        return None
    try:
        return float(s)
    except Exception:
        return None


def _parse_volume(value: str):
    num = _parse_float(value)
    if num is None:
        return None
    if num < 0:
        return None
    return int(num)


def _resolve_path(path_value: str | None) -> str | None:
    if not path_value:
        return None
    if os.path.isabs(path_value):
        return path_value
    return os.path.join(ROOT_DIR, path_value)


def _find_exact_index(headers: list[str], candidates: list[str]) -> int | None:
    for candidate in candidates:
        if candidate in headers:
            return headers.index(candidate)
    return None


def migrate_csv_to_db(
    csv_path: str | None = None,
    db_path: str | None = None,
    processed_dir: str | None = None,
) -> dict:
    _load_env()

    csv_path = _resolve_path(csv_path or os.getenv("CSV_PATH"))
    db_path = _resolve_path(db_path or os.getenv("DB_PATH"))
    processed_dir = _resolve_path(processed_dir or "data/processed")

    if not csv_path or not db_path:
        return {
            "ok": False,
            "error": "Missing CSV_PATH or DB_PATH in environment.",
        }

    if not os.path.exists(csv_path):
        return {"ok": False, "error": "CSV file does not exist."}

    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    os.makedirs(processed_dir, exist_ok=True)

    with open(csv_path, "r", newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        raw_headers = next(reader)

    normalized_headers = _make_unique([_normalize_header(h) for h in raw_headers])

    idx_date = _find_exact_index(normalized_headers, ["date", "bhavcopy_date"])
    idx_symbol = _find_exact_index(normalized_headers, ["symbol"])
    idx_open = _find_exact_index(normalized_headers, ["open", "open_price"])
    idx_high = _find_exact_index(normalized_headers, ["high", "high_price"])
    idx_low = _find_exact_index(normalized_headers, ["low", "low_price"])
    idx_close = _find_exact_index(normalized_headers, ["close", "closing_price", "close_price"])
    idx_volume = _find_exact_index(
        normalized_headers,
        [
            "volume",
            "qty_/_contracts_traded",
            "qty_contracts_traded",
            "quantity",
            "qty_traded",
            "traded_volume",
        ],
    )

    required = {
        "date": idx_date,
        "symbol": idx_symbol,
        "open": idx_open,
        "high": idx_high,
        "low": idx_low,
        "close": idx_close,
        "volume": idx_volume,
    }

    missing = [name for name, idx in required.items() if idx is None]
    if missing:
        return {
            "ok": False,
            "error": f"Missing required columns: {', '.join(missing)}",
        }

    date_col = normalized_headers[idx_date]
    symbol_col = normalized_headers[idx_symbol]

    price_indices = {
        idx_open: "open",
        idx_high: "high",
        idx_low: "low",
        idx_close: "close",
    }

    drop_counts = {
        "missing_symbol": 0,
        "invalid_date": 0,
        "invalid_price": 0,
        "invalid_volume": 0,
    }

    inserted = 0
    total = 0
    chunk = []
    chunk_size = 50_000

    processed_name = os.path.splitext(os.path.basename(csv_path))[0] + "_cleaned.csv"
    processed_tmp = os.path.join(processed_dir, processed_name + ".tmp")
    processed_final = os.path.join(processed_dir, processed_name)

    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("DROP TABLE IF EXISTS stocks")

        column_defs = []
        for idx, col in enumerate(normalized_headers):
            if idx == idx_date:
                col_type = "TEXT"
            elif idx == idx_symbol:
                col_type = "TEXT"
            elif idx in price_indices:
                col_type = "REAL"
            elif idx == idx_volume:
                col_type = "INTEGER"
            else:
                col_type = "TEXT"
            column_defs.append(f"\"{col}\" {col_type}")

        cur.execute(f"CREATE TABLE stocks ({', '.join(column_defs)})")

        insert_cols = ", ".join(f"\"{col}\"" for col in normalized_headers)
        placeholders = ", ".join("?" for _ in normalized_headers)
        insert_sql = f"INSERT INTO stocks ({insert_cols}) VALUES ({placeholders})"

        with open(csv_path, "r", newline="", encoding="utf-8") as handle, open(
            processed_tmp,
            "w",
            newline="",
            encoding="utf-8",
        ) as processed_handle:
            reader = csv.reader(handle)
            writer = csv.writer(processed_handle)

            _ = next(reader)  # header
            writer.writerow(normalized_headers)

            for row in reader:
                total += 1
                if len(row) < len(normalized_headers):
                    row = row + [""] * (len(normalized_headers) - len(row))
                elif len(row) > len(normalized_headers):
                    row = row[: len(normalized_headers)]

                raw_date = row[idx_date] if idx_date < len(row) else ""
                parsed_date = _parse_date(raw_date)
                if not parsed_date:
                    drop_counts["invalid_date"] += 1
                    continue

                raw_symbol = row[idx_symbol] if idx_symbol < len(row) else ""
                symbol = (raw_symbol or "").strip().upper()
                if not symbol:
                    drop_counts["missing_symbol"] += 1
                    continue

                price_values = {}
                invalid_price = False
                for idx, name in price_indices.items():
                    raw_val = row[idx] if idx < len(row) else ""
                    val = _parse_float(raw_val)
                    if val is None:
                        invalid_price = True
                        break
                    price_values[idx] = val
                if invalid_price:
                    drop_counts["invalid_price"] += 1
                    continue

                raw_volume = row[idx_volume] if idx_volume < len(row) else ""
                volume_val = _parse_volume(raw_volume)
                if volume_val is None:
                    drop_counts["invalid_volume"] += 1
                    continue

                cleaned = [col.strip() if isinstance(col, str) else col for col in row]
                cleaned[idx_date] = parsed_date.isoformat()
                cleaned[idx_symbol] = symbol
                cleaned[idx_volume] = volume_val
                for idx, val in price_values.items():
                    cleaned[idx] = val

                chunk.append(cleaned)
                writer.writerow([val if val is not None else "" for val in cleaned])

                if len(chunk) >= chunk_size:
                    cur.executemany(insert_sql, chunk)
                    conn.commit()
                    inserted += len(chunk)
                    chunk.clear()

        if chunk:
            cur.executemany(insert_sql, chunk)
            conn.commit()
            inserted += len(chunk)
            chunk.clear()

        if os.path.exists(processed_final):
            os.remove(processed_final)
        os.replace(processed_tmp, processed_final)

        cur.execute("CREATE INDEX IF NOT EXISTS idx_symbol ON stocks(symbol)")
        cur.execute(f"CREATE INDEX IF NOT EXISTS idx_date ON stocks(\"{date_col}\")")
        cur.execute(
            f"CREATE INDEX IF NOT EXISTS idx_symbol_date ON stocks(symbol, \"{date_col}\")"
        )

        conn.commit()

        cur.execute("SELECT COUNT(*) FROM stocks")
        count_rows = cur.fetchone()[0]
        cur.execute(f"SELECT MIN(\"{date_col}\"), MAX(\"{date_col}\") FROM stocks")
        min_date, max_date = cur.fetchone()
        cur.execute("SELECT COUNT(DISTINCT symbol) FROM stocks")
        unique_symbols = cur.fetchone()[0]

    finally:
        conn.close()

    return {
        "ok": True,
        "total_rows": total,
        "inserted_rows": inserted,
        "dropped": drop_counts,
        "verification": {
            "row_count": count_rows,
            "min_date": min_date,
            "max_date": max_date,
            "unique_symbols": unique_symbols,
        },
    }


def main() -> int:
    result = migrate_csv_to_db()
    if not result.get("ok"):
        print(result.get("error", "Migration failed."))
        return 1

    print("Migration completed.")
    print(f"- Total rows processed: {result['total_rows']}")
    print(f"- Inserted rows: {result['inserted_rows']}")
    print("- Dropped rows:")
    for reason, count in result["dropped"].items():
        print(f"  - {reason}: {count}")

    verification = result["verification"]
    print("- Verification:")
    print(f"  - row_count: {verification['row_count']}")
    print(f"  - date_range: {verification['min_date']} to {verification['max_date']}")
    print(f"  - unique_symbols: {verification['unique_symbols']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
