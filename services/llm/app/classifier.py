"""
Query intent classifier for TalkMarket.

Classifies a natural-language query into one of:
  INDICATOR  – technical indicator request (RSI, SMA, EMA …)
  RETRIEVAL  – price / OHLC / volume lookup
  COMPARISON – compare two or more symbols
  RANDOM     – random stock picks
  GENERAL    – anything else

Returns a dict: {"intent": str, "params": dict}
"""

import re
try:
    from thefuzz import process, fuzz
except ModuleNotFoundError:
    import difflib

    def _ratio(a: str, b: str) -> int:
        return int(difflib.SequenceMatcher(None, a, b).ratio() * 100)

    def _partial_ratio(a: str, b: str) -> int:
        if not a or not b:
            return 0
        a = a.strip()
        b = b.strip()
        if len(a) > len(b):
            a, b = b, a
        best = 0
        window = len(a)
        for i in range(0, len(b) - window + 1):
            score = _ratio(a, b[i:i + window])
            if score > best:
                best = score
                if best == 100:
                    break
        return best

    def _token_set_ratio(a: str, b: str) -> int:
        set_a = set(a.split())
        set_b = set(b.split())
        intersection = " ".join(sorted(set_a & set_b))
        diff_a = " ".join(sorted(set_a - set_b))
        diff_b = " ".join(sorted(set_b - set_a))
        combined1 = (intersection + " " + diff_a).strip()
        combined2 = (intersection + " " + diff_b).strip()
        return max(
            _ratio(intersection, combined1),
            _ratio(intersection, combined2),
            _ratio(combined1, combined2),
        )

    class _FuzzShim:
        @staticmethod
        def ratio(a, b):
            return _ratio(a, b)

        @staticmethod
        def partial_ratio(a, b):
            return _partial_ratio(a, b)

        @staticmethod
        def token_set_ratio(a, b):
            return _token_set_ratio(a, b)

    class _ProcessShim:
        @staticmethod
        def extractOne(query, choices, scorer=None):
            if not choices:
                return (None, 0)
            best_match = None
            best_score = -1
            scorer = scorer or _ratio
            for choice in choices:
                score = scorer(query, choice)
                if score > best_score:
                    best_score = score
                    best_match = choice
            return (best_match, best_score)

    process = _ProcessShim()
    fuzz = _FuzzShim()

# ---------------------------------------------------------------------------
# Indicator metadata
# ---------------------------------------------------------------------------

_INDICATOR_KEYWORDS = {
    "RSI":  ["rsi", "relative strength index", "relative strength"],
    "SMA":  ["sma", "simple moving average"],
    "EMA":  ["ema", "exponential moving average"],
    "MACD": ["macd", "moving average convergence divergence"],
    "BB":   ["bollinger", "bbands", "bollinger bands"],
    "ATR":  ["atr", "average true range"],
    "VWAP": ["vwap", "volume weighted average"],
}

_INDICATOR_DEFAULT_PERIOD = {
    "RSI": 14, "SMA": 20, "EMA": 20,
    "MACD": 26, "BB": 20, "ATR": 14, "VWAP": 0,
}

# Words that look like ticker symbols but are not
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
    "HIGHEST", "LOWEST", "TOP", "BOTTOM", "MOST", "LEAST",
    "MAX", "MIN", "CHEAPEST", "EXPENSIVE", "EXPENSIVEST",
}

for keywords in _INDICATOR_KEYWORDS.values():
    for kw in keywords:
        # Split multi-word phrases (e.g., "relative strength") and add each word
        for word in kw.split():
            _STOPWORDS.add(word.upper())

_RETRIEVAL_KEYWORDS = [
    "price", "ohlc", "open", "close", "high", "low",
    "volume", "change", "prev close", "previous close",
    "ltp", "last traded", "market cap",
]

_COMPARISON_KEYWORDS = [
    "vs", "versus", "compare", "comparison", "against",
]

_TIME_UNITS = {
    "day": 1, "days": 1,
    "week": 7, "weeks": 7,
    "month": 30, "months": 30,
    "year": 365, "years": 365,
}

_ALIAS_CLEAN_RE = re.compile(r"[^A-Z0-9]+")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _normalize_alias(text: str) -> str:
    cleaned = _ALIAS_CLEAN_RE.sub(" ", text.upper())
    return re.sub(r"\s+", " ", cleaned).strip()


def _extract_time_context(query: str) -> dict:
    q = (query or "").lower()
    offset_days = None

    m = re.search(
        r"\b(\d{1,3})\s*(day|days|week|weeks|month|months|year|years)\s*(ago|back)\b",
        q,
    )
    if m:
        offset_days = int(m.group(1)) * _TIME_UNITS[m.group(2)]
    else:
        if "yesterday" in q:
            offset_days = 1
        elif "today" in q:
            offset_days = 0
        else:
            m = re.search(r"\blast\s+(week|month|year)\b", q)
            if m:
                offset_days = _TIME_UNITS[m.group(1)]

    cleaned = q
    cleaned = re.sub(
        r"\b\d{1,3}\s*(day|days|week|weeks|month|months|year|years)\s*(ago|back)\b",
        " ",
        cleaned,
    )
    cleaned = re.sub(r"\b(yesterday|today)\b", " ", cleaned)
    cleaned = re.sub(r"\blast\s+(week|month|year)\b", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    return {"offset_days": offset_days, "cleaned_query": cleaned}


def _best_indicator_match(query: str) -> tuple[str | None, int]:
    q = query.lower()
    best_indicator = None
    best_score = 0

    for indicator, keywords in _INDICATOR_KEYWORDS.items():
        for kw in keywords:
            score = max(
                fuzz.partial_ratio(q, kw),
                fuzz.token_set_ratio(q, kw),
            )
            if kw in q:
                score = max(score, 95)
            if score > best_score:
                best_score = score
                best_indicator = indicator

    return best_indicator, best_score


def _match_alias(normalized_query: str, alias_map: dict[str, str]) -> str | None:
    if not alias_map or not normalized_query:
        return None
    for alias in sorted(alias_map.keys(), key=len, reverse=True):
        if alias in normalized_query:
            return alias_map[alias]
    return None


def _match_aliases(normalized_query: str, alias_map: dict[str, str]) -> list[str]:
    if not alias_map or not normalized_query:
        return []
    matches = []
    for alias in sorted(alias_map.keys(), key=len, reverse=True):
        if alias in normalized_query:
            matches.append(alias_map[alias])
    return list(dict.fromkeys(matches))


def _fuzzy_alias_match(normalized_query: str, alias_map: dict[str, str]) -> str | None:
    if not alias_map or not normalized_query:
        return None
    alias_keys = list(alias_map.keys())
    best_match, score = process.extractOne(
        normalized_query,
        alias_keys,
        scorer=fuzz.partial_ratio,
    )
    if score >= 85:
        return alias_map.get(best_match)
    return None


def _fuzzy_match_symbol(candidate: str, valid_symbols: list[str]) -> str | None:
    """Use fuzzy matching to correct slight typos in tickers."""
    if not valid_symbols:
        return candidate
    
    # Exact match first for speed
    if candidate in valid_symbols:
        return candidate
        
    best_match, score = process.extractOne(candidate, valid_symbols)
    # Threshold 80 allows slightly misspelled names (e.g. RELYANCE -> RELIANCE)
    if score >= 80:
        return best_match
    return None


def _extract_symbol(
    query: str,
    valid_symbols: list[str],
    alias_map: dict[str, str] | None = None,
) -> str | None:
    """Pick the most likely stock ticker from the (already-uppercased) query, using fuzzy matching."""
    alias_map = alias_map or {}
    normalized_query = _normalize_alias(query)
    alias_match = _match_alias(normalized_query, alias_map)
    if alias_match:
        return alias_match

    candidates = re.findall(r"\b([A-Z0-9&]{2,12})\b", query.upper())

    picks = []
    for c in candidates:
        if c.isdigit():
            continue
        # If the candidate perfectly matches a stopword, skip it
        if c in _STOPWORDS:
            continue
            
        # If it's a very close misspelling of a stopword (e.g. "REELITVE" to "RELATIVE"), skip it
        is_stop = False
        for stop in _STOPWORDS:
            if fuzz.ratio(c, stop) >= 70:
                is_stop = True
                break
        
        if is_stop:
            continue
            
        picks.append(c)

    if not picks:
        fuzzy_alias = _fuzzy_alias_match(normalized_query, alias_map)
        if fuzzy_alias:
            return fuzzy_alias
        return None
        
    if not valid_symbols:
        return picks[0]

    best_overall_match = None
    highest_score = 0
    
    for p in picks:
        # Exact match is an immediate winner
        if p in valid_symbols:
            return p
            
        match, score = process.extractOne(p, valid_symbols)
        if score > highest_score:
            highest_score = score
            best_overall_match = match
            
    if highest_score >= 80:
        return best_overall_match
    return None


def _extract_symbols(
    query: str,
    valid_symbols: list[str],
    alias_map: dict[str, str] | None = None,
) -> list[str]:
    """Extract all plausible ticker symbols from the (already-uppercased) query."""
    alias_map = alias_map or {}
    normalized_query = _normalize_alias(query)

    resolved = []
    resolved.extend(_match_aliases(normalized_query, alias_map))

    candidates = re.findall(r"\b([A-Z0-9&]{2,12})\b", query.upper())
    picks = [c for c in candidates if c not in _STOPWORDS and not c.isdigit()]

    for p in picks:
        match = _fuzzy_match_symbol(p, valid_symbols)
        if match:
            resolved.append(match)
    if not resolved:
        fuzzy_alias = _fuzzy_alias_match(normalized_query, alias_map)
        if fuzzy_alias:
            resolved.append(fuzzy_alias)
    return list(dict.fromkeys(resolved))  # preserve order, kill dupes


def _extract_period(query: str, default: int) -> int:
    """Pull the first standalone integer from query as the indicator period."""
    m = re.search(r"\b(\d{1,3})\b", query)
    if m:
        val = int(m.group(1))
        if 1 <= val <= 500:
            return val
    return default


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def classify(query: str, data_source=None) -> dict:
    """
    Classify the query and return a dict with keys:
        intent  – str
        params  – dict (contents depend on intent)
    """
    q_lower = query.lower().strip()
    q_upper = query.upper().strip()
    
    valid_symbols = []
    alias_map = {}
    if data_source and hasattr(data_source, "get_all_symbols"):
        try:
            valid_symbols = data_source.get_all_symbols()
        except:
            pass
    if data_source and hasattr(data_source, "get_symbol_aliases"):
        try:
            alias_map = data_source.get_symbol_aliases() or {}
        except:
            alias_map = {}

    # ── RANDOM ──────────────────────────────────────────────────────────────
    if "random" in q_lower and any(
        w in q_lower for w in ("stock", "stocks", "symbol", "symbols")
    ):
        m = re.search(r"\b(\d{1,2})\b", q_lower)
        k = int(m.group(1)) if m else 5
        return {"intent": "RANDOM", "params": {"count": k}, "confidence": 0.9}

    # ── INDICATOR ────────────────────────────────────────────────────────────
    time_context = _extract_time_context(q_lower)
    indicator, ind_score = _best_indicator_match(q_lower)

    if indicator and ind_score >= 75:
        default_period = _INDICATOR_DEFAULT_PERIOD.get(indicator, 14)
        period = _extract_period(time_context["cleaned_query"], default_period)
        symbol = _extract_symbol(q_upper, valid_symbols, alias_map=alias_map)
        confidence = min(1.0, max(0.5, ind_score / 100.0))
        if not symbol:
            confidence = min(confidence, 0.4)
        params = {
            "indicator": indicator,
            "period": period,
            "symbol": symbol,
        }
        if time_context["offset_days"] is not None:
            params["as_of_days_ago"] = time_context["offset_days"]
        return {
            "intent": "INDICATOR",
            "params": params,
            "confidence": confidence,
        }

    # ── COMPARISON ───────────────────────────────────────────────────────────
    if any(kw in q_lower for kw in _COMPARISON_KEYWORDS):
        symbols = _extract_symbols(q_upper, valid_symbols, alias_map=alias_map)
        if len(symbols) >= 2:
            confidence = 0.8
        elif len(symbols) == 1:
            confidence = 0.6
        else:
            confidence = 0.4
        return {
            "intent": "COMPARISON",
            "params": {"symbols": symbols},
            "confidence": confidence,
        }

    # ── RETRIEVAL ────────────────────────────────────────────────────────────
    if any(kw in q_lower for kw in _RETRIEVAL_KEYWORDS):
        symbol = _extract_symbol(q_upper, valid_symbols, alias_map=alias_map)
        confidence = 0.8 if symbol else 0.4
        return {
            "intent": "RETRIEVAL",
            "params": {"symbol": symbol},
            "confidence": confidence,
        }

    # ── GENERAL ──────────────────────────────────────────────────────────────
    return {"intent": "GENERAL", "params": {}, "confidence": 0.3}


def get_indicator_list() -> list[str]:
    return list(_INDICATOR_KEYWORDS.keys())


def get_indicator_defaults() -> dict[str, int]:
    return dict(_INDICATOR_DEFAULT_PERIOD)


def resolve_symbol(
    text: str | None,
    valid_symbols: list[str],
    alias_map: dict[str, str] | None = None,
) -> str | None:
    if not text:
        return None
    return _extract_symbol(str(text).upper(), valid_symbols, alias_map=alias_map)


def resolve_symbols(
    symbols: list[str] | None,
    valid_symbols: list[str],
    alias_map: dict[str, str] | None = None,
) -> list[str]:
    if not symbols:
        return []
    resolved = []
    for sym in symbols:
        match = _extract_symbol(str(sym).upper(), valid_symbols, alias_map=alias_map)
        if match:
            resolved.append(match)
    return list(dict.fromkeys(resolved))
