"""
Technical indicator calculations for TalkMarket.

All functions accept a list of closing prices (floats) in chronological
order (oldest first) and return a rounded float or raise InsufficientDataError 
if there is insufficient data.

No external dependencies – stdlib only.
"""

from __future__ import annotations

class InsufficientDataError(Exception):
    """Raised when an indicator calculation does not have enough data points."""
    pass

# ---------------------------------------------------------------------------
# RSI – Wilder's Smoothed Moving Average method
# ---------------------------------------------------------------------------

def compute_rsi(closes: list[float], period: int = 14) -> float:
    """
    RSI using Wilder's smoothing (the standard definition).

    Requires at least `period + 1` data points to produce a single value.
    Runs Wilder's smoothing over *all* available data after the seed window
    so the result improves with more history (recommends 3× the period).
    """
    required = period + 1
    if len(closes) < required:
        raise InsufficientDataError(f"RSI needs at least {required} data points, got {len(closes)}")

    # Seed: plain average of gains/losses over the first `period` changes
    gains, losses = [], []
    for i in range(1, period + 1):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))

    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period

    # Wilder's smoothing for every subsequent bar
    for i in range(period + 1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gain = max(diff, 0.0)
        loss = max(-diff, 0.0)
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period

    if avg_loss == 0.0:
        return 100.0

    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 2)


# ---------------------------------------------------------------------------
# SMA
# ---------------------------------------------------------------------------

def compute_sma(closes: list[float], period: int) -> float:
    """Simple Moving Average of the last `period` closes."""
    if len(closes) < period:
        raise InsufficientDataError(f"SMA needs at least {period} data points, got {len(closes)}")
    return round(sum(closes[-period:]) / period, 2)


# ---------------------------------------------------------------------------
# EMA
# ---------------------------------------------------------------------------

def compute_ema(closes: list[float], period: int) -> float:
    """
    Exponential Moving Average.
    Seeded with the SMA of the first `period` values, then applies the
    standard multiplier k = 2 / (period + 1).
    """
    if len(closes) < period:
        raise InsufficientDataError(f"EMA needs at least {period} data points, got {len(closes)}")

    k = 2.0 / (period + 1)
    ema = sum(closes[:period]) / period  # seed
    for price in closes[period:]:
        ema = price * k + ema * (1.0 - k)
    return round(ema, 2)


# ---------------------------------------------------------------------------
# MACD (signal line only – returns (macd_line, signal_line, histogram))
# ---------------------------------------------------------------------------

def compute_macd(
    closes: list[float],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> dict:
    """
    MACD indicator.
    Returns dict with keys: macd, signal, histogram  (all rounded to 2dp)
    or raises InsufficientDataError if there is insufficient data.
    """
    if len(closes) < slow + signal:
        raise InsufficientDataError(f"MACD needs at least {slow + signal} data points, got {len(closes)}")

    try:
        fast_ema = compute_ema(closes, fast)
        slow_ema = compute_ema(closes, slow)
    except InsufficientDataError as e:
        raise InsufficientDataError(f"MACD failed to compute sub-EMA: {e}")

    macd_line = round(fast_ema - slow_ema, 2)

    # Build a series of macd values to compute the signal EMA
    # We need `signal` bars of macd history – approximate from available data
    macd_series = []
    k_fast = 2.0 / (fast + 1)
    k_slow = 2.0 / (slow + 1)

    e_fast = sum(closes[:fast]) / fast
    e_slow = sum(closes[:slow]) / slow

    for price in closes[slow:]:
        e_fast = price * k_fast + e_fast * (1.0 - k_fast)
        e_slow = price * k_slow + e_slow * (1.0 - k_slow)
        macd_series.append(e_fast - e_slow)

    try:
        signal_line = compute_ema(macd_series, signal)
    except InsufficientDataError as e:
         raise InsufficientDataError(f"MACD failed to compute signal line: {e}")

    histogram = round(macd_line - signal_line, 2)
    return {"macd": macd_line, "signal": round(signal_line, 2), "histogram": histogram}


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

def compute(indicator: str, period: int, closes: list[float]) -> float | dict:
    """
    Unified dispatcher.

    indicator – uppercase string: "RSI", "SMA", "EMA", "MACD"
    period    – primary period parameter
    closes    – list of closing prices, oldest first

    Returns computed value or raises InsufficientDataError if insufficient data.
    """
    ind = indicator.upper()
    if ind == "RSI":
        return compute_rsi(closes, period)
    if ind == "SMA":
        return compute_sma(closes, period)
    if ind == "EMA":
        return compute_ema(closes, period)
    if ind == "MACD":
        return compute_macd(closes)
        
    raise ValueError(f"Unknown indicator: {indicator}")
