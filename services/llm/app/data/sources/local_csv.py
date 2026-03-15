import csv
import difflib
import os
import re
import random
from datetime import datetime

from .base import DataSource

DATE_FORMATS = ["%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y"]
_ALIAS_CLEAN_RE = re.compile(r"[^A-Z0-9]+")
_CORP_SUFFIXES = {
  "LIMITED", "LTD", "LTD.", "LIMITED.",
  "PVT", "PVT.", "PRIVATE",
  "CO", "CO.", "COMPANY",
  "CORP", "CORPORATION",
  "INC", "INC.",
}
_STOPWORDS = {
  "RSI", "SMA", "EMA", "MACD", "ATR", "BB", "VWAP",
  "THE", "OF", "GET", "GIVE", "ME", "STOCK", "STOCKS",
  "FOR", "WHAT", "IS", "ARE", "SHOW", "PRICE", "OHLC",
  "AND", "OR", "A", "AN", "IN", "ON", "AT", "BY", "TO",
  "FROM", "WITH", "VS", "VERSUS", "DAYS", "DAY", "PERIOD",
  "MOVING", "AVERAGE", "RELATIVE", "STRENGTH", "INDEX",
  "SIMPLE", "EXPONENTIAL", "VOLUME", "CLOSE", "OPEN",
  "HIGH", "LOW", "CHANGE", "PREV", "PREVIOUS", "RANDOM",
  "SYMBOL", "SYMBOLS", "COMPARE", "COMPARISON", "LAST",
  "PAST", "RECENT", "CURRENT", "TODAY", "WEEKLY", "MONTHLY",
  "MARKET", "CAP",
  "HIGHEST", "LOWEST", "TOP", "BOTTOM", "MOST", "LEAST",
  "MAX", "MIN", "CHEAPEST", "EXPENSIVE", "EXPENSIVEST",
}

class LocalCsvSource(DataSource):
  def __init__(self, data_dir, bhavcopy_path=None):
    self.data_dir = data_dir
    # Ignore passed in bhavcopy_path, point to the specifically curated equities split instead.
    # The monolithic raw file takes too long to search.
    self.bhavcopy_path = "data/processed/bhavcopy_equities.csv" 
    
    self._loaded = False
    self._rows = []
    self._by_symbol = {}
    self._dataset_date = None
    self._symbols_loaded = False
    self._eq_symbols: list[str] = []
    self._symbol_aliases: dict[str, str] = {}
    self._alias_keys_sorted: list[str] = []
    self._symbol_meta: dict[str, dict] = {}

  def _parse_date(self, value):
    for fmt in DATE_FORMATS:
      try:
        return datetime.strptime(value, fmt).date()
      except Exception:
        pass
    return None

  def _load(self):
    if self._loaded:
      return
    if not os.path.exists(self.bhavcopy_path):
      self._loaded = True
      return

    eq_symbols_set = set()
    meta_accumulators = {}

    with open(self.bhavcopy_path, "r", newline="", encoding="utf-8") as handle:
      reader = csv.DictReader(handle)
      for row in reader:
        self._rows.append(row)
        symbol = (row.get("symbol") or row.get("Symbol") or "").strip().upper()
        if symbol:
          self._by_symbol[symbol] = row
          eq_symbols_set.add(symbol)
        date_val = row.get("date") or row.get("Bhavcopy Date") or row.get("Date")
        if date_val:
          parsed_date = self._parse_date(date_val)
          if parsed_date and (self._dataset_date is None or parsed_date > self._dataset_date):
            self._dataset_date = parsed_date

        if symbol:
          sec_name = (
            row.get("Security Name")
            or row.get("security_name")
            or row.get("Security")
            or ""
          )
          alias = self._normalize_alias(sec_name)
          if alias and " " in alias and len(alias) >= 5:
            self._symbol_aliases.setdefault(alias, symbol)
            trimmed = self._strip_corp_suffix(alias)
            if trimmed and trimmed != alias and " " in trimmed and len(trimmed) >= 5:
              self._symbol_aliases.setdefault(trimmed, symbol)

          high = self._coerce_float(row.get("high") or row.get("High Price"))
          low = self._coerce_float(row.get("low") or row.get("Low Price"))
          volume = self._coerce_float(row.get("volume") or row.get("Qty / Contracts Traded"))

          meta = meta_accumulators.setdefault(
            symbol, {"total_volume": 0.0, "range_sum": 0.0, "range_count": 0}
          )
          if volume is not None:
            meta["total_volume"] += volume
          if high is not None and low is not None and high >= low:
            meta["range_sum"] += (high - low)
            meta["range_count"] += 1

    self._eq_symbols = list(eq_symbols_set)
    self._alias_keys_sorted = sorted(self._symbol_aliases.keys(), key=len, reverse=True)
    self._symbol_meta = {}
    for sym, meta in meta_accumulators.items():
      avg_range = None
      if meta["range_count"]:
        avg_range = meta["range_sum"] / meta["range_count"]
      self._symbol_meta[sym] = {
        "total_volume": meta["total_volume"],
        "avg_daily_range": avg_range,
        "range_days": meta["range_count"],
      }
    self._loaded = True

  def get_all_symbols(self) -> list[str]:
      self._load()
      return self._eq_symbols

  def get_symbol_aliases(self) -> dict[str, str]:
      self._load()
      return self._symbol_aliases

  def _normalize_alias(self, value: str) -> str:
      cleaned = _ALIAS_CLEAN_RE.sub(" ", (value or "").upper())
      return re.sub(r"\s+", " ", cleaned).strip()

  def _strip_corp_suffix(self, alias: str) -> str:
      parts = (alias or "").split()
      while parts and parts[-1] in _CORP_SUFFIXES:
        parts = parts[:-1]
      return " ".join(parts)

  def _coerce_float(self, value):
      if value is None:
        return None
      if isinstance(value, (int, float)):
        return float(value)
      s = str(value).replace(",", "").strip()
      if not s:
        return None
      try:
        return float(s)
      except Exception:
        return None

  def _extract_symbols(self, query):
    self._load()
    if not query:
      return []

    query_upper = query.upper()
    normalized = self._normalize_alias(query_upper)

    resolved = []
    for alias in self._alias_keys_sorted:
      if alias in normalized:
        resolved.append(self._symbol_aliases[alias])

    candidates = re.findall(r"\b[A-Z0-9]{2,12}\b", query_upper)
    for cand in candidates:
      if cand.isdigit() or cand in _STOPWORDS:
        continue
      sym = self._resolve_symbol(cand)
      if sym:
        resolved.append(sym)

    return list(dict.fromkeys(resolved))

  def _resolve_symbol(self, candidate: str) -> str | None:
    if candidate in self._by_symbol:
      return candidate
    if not self._eq_symbols:
      return candidate
    matches = difflib.get_close_matches(candidate, self._eq_symbols, n=1, cutoff=0.8)
    if matches:
      return matches[0]
    return None

  def direct_answer(self, query):
    q = (query or "").lower()
    if "random" not in q:
      return None
    if "stock" not in q and "stocks" not in q and "symbol" not in q and "symbols" not in q:
      return None

    m = re.search(r"\b(\d{1,2})\b", q)
    k = int(m.group(1)) if m else 5
    k = max(1, min(20, k))

    if not os.path.exists(self.bhavcopy_path):
      return f"No dataset loaded at {self.bhavcopy_path}."

    symbols = []
    seen = set()
    max_rows = 200000
    with open(self.bhavcopy_path, "r", newline="", encoding="utf-8") as handle:
      reader = csv.DictReader(handle)
      for i, row in enumerate(reader):
        if i >= max_rows:
          break
        sym = (row.get("symbol") or row.get("Symbol") or "").strip().upper()
        if not sym or sym in seen:
          continue
        seen.add(sym)
        symbols.append(sym)
        if len(symbols) >= 1000:
          break

    if not symbols:
      return "No symbols found in dataset."

    picks = random.sample(symbols, k=min(k, len(symbols)))
    return "Random stocks (from filtered equities):\n" + "\n".join(f"- {s}" for s in picks)

  def get_context(self, query):
    self._load()

    if not self._rows:
      return {
        "summary": f"No dataset loaded at {self.bhavcopy_path}."
      }

    symbols = self._extract_symbols(query)
    match = None
    for sym in symbols:
      if sym in self._by_symbol:
        match = sym
        break

    context = {
      "summary": "Equities dataset loaded.",
      "dataset_date": str(self._dataset_date) if self._dataset_date else None,
      "row_count": len(self._rows)
    }

    if match:
      row = self._by_symbol[match]
      try:
        prev_close = float(row.get("Previous Close Price") or 0)
        close = float(row.get("close") or row.get("Closing Price") or 0)
        change = close - prev_close
        change_pct = (change / prev_close * 100) if prev_close else 0
      except Exception:
        prev_close = close = change = change_pct = 0

      context["symbol"] = match
      context["ohlc"] = {
        "open": row.get("open") or row.get("Open Price"),
        "high": row.get("high") or row.get("High Price"),
        "low": row.get("low") or row.get("Low Price"),
        "close": row.get("close") or row.get("Closing Price")
      }
      context["prev_close"] = prev_close
      context["change"] = change
      context["change_pct"] = change_pct
      context["volume"] = row.get("volume") or row.get("Qty / Contracts Traded")
      context["security_name"] = row.get("Security Name")
      if match in self._symbol_meta:
        context["meta"] = self._symbol_meta[match]

    return context

  def get_series(self, symbol: str, n_days: int = 200, end_offset: int = 0) -> list:
    """
    Return the last `n_days` closing prices for `symbol`,
    sorted chronologically (oldest first).
    """
    if not os.path.exists(self.bhavcopy_path):
      return []

    symbol = symbol.strip().upper()
    records: list[tuple] = []  

    with open(self.bhavcopy_path, "r", newline="", encoding="utf-8") as handle:
      reader = csv.DictReader(handle)
      for row in reader:
        sym = (row.get("symbol") or row.get("Symbol") or "").strip().upper()
        if sym != symbol:
          continue
        
        # We don't strictly need to check `series == "EQ"` here anymore because 
        # `bhavcopy_equities.csv` only contains equities, but it's safe to keep if present.
        series = (row.get("series") or row.get("Series") or "").strip().upper()
        if series and series not in ("EQ", "BE", "SM", "ST"):
           continue

        date_val = row.get("date") or row.get("Bhavcopy Date") or row.get("Date")
        date = self._parse_date(date_val) if date_val else None
        if not date:
          continue
        try:
          close = float(row.get("close") or row.get("Closing Price") or 0)
        except (TypeError, ValueError):
          continue
        if close > 0:
          records.append((date, close))

    if not records:
      return []

    records.sort(key=lambda x: x[0])
    if end_offset > 0:
      records = records[:-end_offset]
    records = records[-n_days:]
    return [c for _, c in records]
