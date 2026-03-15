import json
import logging
import os
import re
import sys
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .core_config import DATA_DIR, BHAVCOPY_PATH
from .providers import get_provider
from .data import get_data_source
from .classifier import (
  classify,
)
from .indicators import compute, InsufficientDataError

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
if ROOT_DIR not in sys.path:
  sys.path.insert(0, ROOT_DIR)

from services.data import get_schema_string, validate_sql, execute_query

app = FastAPI()
logger = logging.getLogger("talkmarket.llm")
if not logger.handlers:
  logging.basicConfig(level=logging.INFO)

# ---------------------------------------------------------------------------
# System prompts per intent
# ---------------------------------------------------------------------------

_PROMPT_RETRIEVAL = (
  "You are a strict stock market data reader. "
  "Use ONLY the provided context. "
  "Output format: Markdown. "
  "Do NOT write code, formulas, external knowledge, or lengthy explanations. "
  "If the context is empty or a value is missing, write: "
  "'Data not available in the provided context.'\n\n"
  "Example:\n"
  "Context:\n"
  "### RELIANCE\n"
  "Symbol: RELIANCE\n"
  "OHLC:\n"
  "| Open | High | Low | Close |\n"
  "| --- | --- | --- | --- |\n"
  "| 2380 | 2410 | 2360 | 2400 |\n"
  "Question: What is the price of Reliance?\n"
  "Answer:\n"
  "### RELIANCE\n"
  "- Close: 2400\n\n"
  "Example (empty):\n"
  "Context:\n"
  "No context available.\n"
  "Question: What is the price of TCS?\n"
  "Answer:\n"
  "Data not available in the provided context."
)

_PROMPT_COMPARISON = (
  "You are a stock market analyst. "
  "Compare the given symbols using ONLY the exact data points provided in the context below. "
  "Output format: Markdown table with one row per symbol. "
  "If a value is missing, use 'Data not available in the provided context.' "
  "Do NOT generate code or guess missing information.\n\n"
  "Example:\n"
  "Context:\n"
  "### RELIANCE\n"
  "Symbol: RELIANCE\n"
  "Close: 2400\n"
  "Volume: 10M\n"
  "### TCS\n"
  "Symbol: TCS\n"
  "Close: 3500\n"
  "Volume: 5M\n"
  "Answer:\n"
  "| Symbol | Close | Volume |\n"
  "| --- | --- | --- |\n"
  "| RELIANCE | 2400 | 10M |\n"
  "| TCS | 3500 | 5M |"
)

_PROMPT_GENERAL = (
  "You are a concise market data assistant. "
  "Use ONLY the provided context to answer the user's question. "
  "Do not write code, teach formulas, or offer financial advice. "
  "If the context does not contain the answer, say "
  "'I do not have enough data to answer that.' "
  "Keep the response under 4 sentences.\n\n"
  "Example:\n"
  "Context:\n"
  "Summary: Equities dataset loaded.\n"
  "Dataset Date: 2024-01-05\n"
  "Question: What is the dataset date?\n"
  "Answer:\n"
  "The dataset date is 2024-01-05."
)

_SQL_ANSWER_PROMPT = (
  "You are a concise stock market assistant. "
  "Use ONLY the results provided. "
  "Respond in plain natural language. "
  "Format all prices with an INR prefix and 2 decimal places. "
  "Format all volumes with comma separators. "
  "Never mention SQL, databases, tables, or queries. "
  "If results are empty, say so clearly and suggest a reason. "
  "Keep answers concise unless the user explicitly asks for detail. "
  "Never make up data."
)

# Minimum data points needed to produce a reliable indicator reading
# (3× the period is the Wilder recommendation; we cap the fetch at 3× period
#  but always request at least 60 days so short periods still get good seeding)
_MIN_SERIES_MULTIPLIER = 3
_MIN_SERIES_DAYS = 60
_SQL_PROVIDER_NAME = "ollama"


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class QueryRequest(BaseModel):
  query: str
  mode: str | None = "voice"
  locale: str | None = "en-IN"
  session_id: str | None = None
  history: list[dict[str, str]] | None = None

class QueryResponse(BaseModel):
  answer: str
  provider: str
  intent: str | None = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _format_indicator_result(
  indicator: str,
  period: int,
  result,
  symbol: str,
  as_of_days_ago: int | None = None,
) -> str:
  suffix = ""
  if as_of_days_ago is not None and as_of_days_ago > 0:
    suffix = f" as of {as_of_days_ago} day(s) ago"
  if isinstance(result, dict):
    # MACD returns a dict
    parts = ", ".join(f"{k}: {v}" for k, v in result.items())
    return f"{indicator}({period}) for {symbol}{suffix}: {parts}"
  return f"{indicator}({period}) for {symbol}{suffix}: {result}"


def _format_context_block(context: dict) -> str:
  if not isinstance(context, dict):
    return str(context)

  symbol = context.get("symbol")
  header = f"### {symbol}" if symbol else "### Context"
  lines = [header]

  summary = context.get("summary")
  if summary:
    lines.append(f"Summary: {summary}")
  dataset_date = context.get("dataset_date")
  if dataset_date:
    lines.append(f"Dataset Date: {dataset_date}")
  row_count = context.get("row_count")
  if row_count is not None:
    lines.append(f"Row Count: {row_count}")
  if symbol:
    lines.append(f"Symbol: {symbol}")
  security_name = context.get("security_name")
  if security_name:
    lines.append(f"Security Name: {security_name}")

  ohlc = context.get("ohlc")
  if isinstance(ohlc, dict) and ohlc:
    lines.append("OHLC:")
    lines.append("| Open | High | Low | Close |")
    lines.append("| --- | --- | --- | --- |")
    lines.append(
      f"| {ohlc.get('open', '-')}"
      f" | {ohlc.get('high', '-')}"
      f" | {ohlc.get('low', '-')}"
      f" | {ohlc.get('close', '-')}"
      " |"
    )

  if "prev_close" in context:
    lines.append(f"Prev Close: {context.get('prev_close')}")
  if "change" in context:
    lines.append(f"Change: {context.get('change')}")
  if "change_pct" in context:
    lines.append(f"Change %: {context.get('change_pct')}")
  if "volume" in context:
    lines.append(f"Volume: {context.get('volume')}")

  meta = context.get("meta")
  if isinstance(meta, dict) and meta:
    lines.append("Meta:")
    lines.append("| Total Volume | Avg Daily Range | Range Days |")
    lines.append("| --- | --- | --- |")
    lines.append(
      f"| {meta.get('total_volume', '-')}"
      f" | {meta.get('avg_daily_range', '-')}"
      f" | {meta.get('range_days', '-')}"
      " |"
    )

  return "\n".join(lines)


def _format_context_for_llm(context) -> str:
  if context is None:
    return "No context available."
  if isinstance(context, str):
    return context.strip() or "No context available."
  if isinstance(context, list):
    if not context:
      return "No context available."
    blocks = [_format_context_block(item) for item in context]
    return "\n\n".join(blocks)
  if isinstance(context, dict):
    if not context:
      return "No context available."
    return _format_context_block(context)
  return str(context)


def _format_history(history) -> str:
  if not history:
    return "None"
  lines = []
  for item in history[-12:]:
    role = str(item.get("role", "")).strip().lower()
    content = str(item.get("content", "")).strip()
    if not content:
      continue
    if role == "user":
      label = "User"
    elif role == "assistant":
      label = "Assistant"
    else:
      label = "Other"
    lines.append(f"{label}: {content}")
  return "\n".join(lines) if lines else "None"


def _build_messages(system_prompt: str, history: list[dict] | None, user_content: str) -> list[dict]:
  messages = [{"role": "system", "content": system_prompt}]
  if history:
    for item in history[-12:]:
      role = str(item.get("role", "")).strip().lower()
      content = str(item.get("content", "")).strip()
      if role in ("user", "assistant") and content:
        messages.append({"role": role, "content": content})
  messages.append({"role": "user", "content": user_content})
  return messages


def _wants_equities(query: str) -> bool:
  if not query:
    return False
  return re.search(r"\bequities?\b", query, flags=re.IGNORECASE) is not None


def _has_equity_filter(sql: str) -> bool:
  lower = sql.lower()
  # Only treat it as an equity filter if the SQL explicitly constrains
  # instrument_type to equity. Segment/series alone are too ambiguous.
  return "instrument_type" in lower and "equity" in lower


def _inject_equity_filter(sql: str) -> str:
  clause = "instrument_type IN ('EQUITY','Equity Shares')"
  lower = sql.lower()
  match = re.search(r"\b(order\s+by|limit|group\s+by|having)\b", lower)
  insert_pos = match.start() if match else len(sql)
  before = sql[:insert_pos].rstrip()
  after = sql[insert_pos:].lstrip()

  if re.search(r"\bwhere\b", lower):
    before = before + " AND " + clause
  else:
    before = before + " WHERE " + clause

  if after:
    return before + " " + after
  return before


def _build_sql_prompt(schema: str) -> str:
  hints = _extract_schema_hints(schema)
  hint_lines = []
  if hints.get("date_col"):
    hint_lines.append(f"- Date column name: {hints['date_col']}")
  if hints.get("close_col"):
    hint_lines.append(f"- Closing price column name: {hints['close_col']}")
  if hints.get("volume_col"):
    hint_lines.append(f"- Volume column name: {hints['volume_col']}")
  hints_block = "\n".join(hint_lines) if hint_lines else ""

  return (
    "You are a SQLite query generator. "
    "Use the schema below and follow the rules exactly.\n\n"
    f"{schema}\n\n"
    "Important column hints:\n"
    f"{hints_block}\n\n"
    "Rules:\n"
    "- Output ONLY a raw SQLite SELECT query.\n"
    "- No explanation, no markdown, no code fences, no preamble.\n"
    "- Use table name: stocks.\n"
    "- For latest/current/today, use a MAX(...) subquery on the date column shown above.\n"
    "- For highest/lowest/top N, use ORDER BY + LIMIT.\n"
    "- For comparisons between symbols, use WHERE symbol IN (...).\n"
    "- For date ranges, use WHERE <date column> BETWEEN ... AND ... using the date column above.\n"
    "- If the question mentions equities/equity stocks, filter with instrument_type IN ('EQUITY','Equity Shares').\n"
    "- If the question cannot be answered from the data, output exactly: CANNOT_ANSWER\n"
    "- Never use DROP, DELETE, INSERT, UPDATE, ALTER, or CREATE.\n"
  )


def _extract_schema_hints(schema: str) -> dict:
  lines = schema.splitlines()
  columns_line = ""
  for line in lines:
    if line.lower().startswith("columns:"):
      columns_line = line
      break

  columns = []
  if columns_line:
    raw = columns_line.split(":", 1)[1].strip()
    for part in raw.split(","):
      name = part.split("(", 1)[0].strip()
      if name:
        columns.append(name)

  date_col = None
  for candidate in ("date", "bhavcopy_date"):
    if candidate in columns:
      date_col = candidate
      break
  if not date_col:
    for col in columns:
      if "date" in col:
        date_col = col
        break

  close_col = None
  for candidate in ("closing_price", "close_price", "close"):
    if candidate in columns:
      close_col = candidate
      break

  volume_col = None
  for candidate in ("volume", "qty_/_contracts_traded", "qty_contracts_traded"):
    if candidate in columns:
      volume_col = candidate
      break

  return {
    "date_col": date_col,
    "close_col": close_col,
    "volume_col": volume_col,
  }


def _clean_llm_text(text: str) -> str:
  if not text:
    return ""
  cleaned = text.strip()
  if cleaned.startswith("```"):
    cleaned = re.sub(r"^```[a-zA-Z]*", "", cleaned).strip()
    cleaned = cleaned.strip("`").strip()
  cleaned = cleaned.strip()
  return cleaned


def _extract_sql(text: str) -> str | None:
  cleaned = _clean_llm_text(text)
  if not cleaned:
    return None
  if cleaned.upper() == "CANNOT_ANSWER":
    return "CANNOT_ANSWER"
  if cleaned.lower().startswith("select"):
    return cleaned.rstrip(";").strip()
  match = re.search(r"(select\\s[\\s\\S]+)", cleaned, flags=re.IGNORECASE)
  if not match:
    return None
  sql = match.group(1)
  if ";" in sql:
    sql = sql.split(";", 1)[0]
  return sql.strip()


def _generate_sql(query: str, history, provider) -> tuple[str | None, str | None]:
  schema = get_schema_string()
  if schema.startswith("Database not found") or schema.startswith("Database not configured"):
    return None, "Database is not ready. Run the migration first."
  if schema.startswith("Table 'stocks' not found"):
    return None, "Database is missing the stocks table. Run the migration first."

  system_prompt = _build_sql_prompt(schema)
  for attempt in range(2):
    prompt = system_prompt
    if attempt == 1:
      prompt += "\nREMINDER: Output only a raw SELECT statement or CANNOT_ANSWER.\n"
    messages = _build_messages(prompt, history, query)
    response = provider.generate("", "", messages=messages)
    sql = _extract_sql(response)
    if sql:
      if _wants_equities(query) and not _has_equity_filter(sql):
        sql = _inject_equity_filter(sql)
      logger.info("Generated SQL: %s", sql)
      return sql, None

  return None, "I could not generate a valid query. Please rephrase your request."


def _answer_via_sql(query: str, history) -> tuple[str, str]:
  provider = get_provider(_SQL_PROVIDER_NAME)
  sql, err = _generate_sql(query, history, provider)
  if err:
    return err, _SQL_PROVIDER_NAME

  if sql == "CANNOT_ANSWER":
    return (
      "I can answer questions about the available stocks data such as prices, "
      "volumes, comparisons, and date ranges. Please rephrase your question.",
      _SQL_PROVIDER_NAME,
    )

  ok, reason = validate_sql(sql)
  if not ok:
    logger.warning("SQL validation failed: %s | sql=%s", reason, sql)
    return "I could not run that request safely. Please rephrase your question.", _SQL_PROVIDER_NAME

  results, error = execute_query(sql)
  if error:
    logger.warning("SQL execution error: %s | sql=%s", error, sql)
    return "I could not run that request right now. Please try again.", _SQL_PROVIDER_NAME

  if not results:
    return (
      "No matching records were found. This could be due to the symbol or "
      "date range not existing in the dataset.",
      _SQL_PROVIDER_NAME,
    )

  results_text = json.dumps(results, ensure_ascii=True)
  try:
    user_content = f"Question: {query}\nResults: {results_text}"
    messages = _build_messages(_SQL_ANSWER_PROMPT, history, user_content)
    answer = provider.generate("", "", messages=messages)
    return answer, _SQL_PROVIDER_NAME
  except Exception:
    if not results:
      return "No results found for that request. Please check the symbol or date range.", _SQL_PROVIDER_NAME
    return "I could not format the answer right now. Please try again.", _SQL_PROVIDER_NAME



# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
def health():
  return {"ok": True}


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest):
  source = get_data_source(DATA_DIR, BHAVCOPY_PATH)
  classification = classify(req.query, data_source=source)
  intent = classification["intent"]
  params = classification["params"]
  history = req.history or []

  # ── RANDOM ──────────────────────────────────────────────────────────────
  if intent == "RANDOM":
    count = int(params.get("count") or 5)
    count = max(1, min(20, count))
    sql = f"SELECT DISTINCT symbol FROM stocks ORDER BY RANDOM() LIMIT {count}"
    results, error = execute_query(sql)
    if not error and results:
      symbols = [r.get("symbol") for r in results if r.get("symbol")]
      if symbols:
        answer = "Random stocks:\n" + "\n".join(f"- {s}" for s in symbols)
        return QueryResponse(answer=answer, provider="db", intent=intent)

    source = get_data_source(DATA_DIR, BHAVCOPY_PATH)
    direct = source.direct_answer(req.query)
    if direct:
      return QueryResponse(answer=direct, provider="data_direct", intent=intent)
    return QueryResponse(
      answer="I could not fetch random stocks right now.",
      provider="db",
      intent=intent,
    )

  # ── INDICATOR ────────────────────────────────────────────────────────────
  if intent == "INDICATOR":
    indicator = params.get("indicator", "RSI")
    period    = params.get("period", 14)
    symbol    = params.get("symbol")
    as_of_days_ago = params.get("as_of_days_ago")

    if not symbol:
      return QueryResponse(
        answer="I could not identify a stock symbol in your question. Please name a specific stock.",
        provider="classifier",
        intent=intent,
      )

    source = get_data_source(DATA_DIR, BHAVCOPY_PATH)
    n_days = max(_MIN_SERIES_DAYS, period * _MIN_SERIES_MULTIPLIER)
    if as_of_days_ago and as_of_days_ago > 0:
      n_days += as_of_days_ago
    try:
      closes = source.get_series(
        symbol,
        n_days=n_days,
        end_offset=as_of_days_ago or 0,
      )
    except Exception as exc:
      raise HTTPException(status_code=502, detail=f"Data read error: {exc}") from exc

    try:
        result = compute(indicator, period, closes)
        answer = _format_indicator_result(
          indicator,
          period,
          result,
          symbol,
          as_of_days_ago=as_of_days_ago,
        )
    except InsufficientDataError as e:
        suffix = (
          f" as of {as_of_days_ago} day(s) ago"
          if as_of_days_ago is not None and as_of_days_ago > 0
          else ""
        )
        answer = f"Could not compute {indicator}({period}) for {symbol}{suffix}: {e}"

    return QueryResponse(answer=answer, provider="calculation_engine", intent=intent)

  # ── SQL (fallback for all non-indicator queries) ─────────────────────────
  answer, provider_name = _answer_via_sql(req.query, history)
  return QueryResponse(answer=answer, provider=provider_name, intent=intent)
