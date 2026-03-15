"""Unit tests for the query intent classifier."""
import pytest
from app.classifier import classify


# ---------------------------------------------------------------------------
# INDICATOR intent
# ---------------------------------------------------------------------------

class TestIndicatorClassification:
    def test_rsi_basic(self):
        r = classify("give me the rsi 14 of the stock heromotoco")
        assert r["intent"] == "INDICATOR"
        assert r["params"]["indicator"] == "RSI"
        assert r["params"]["period"] == 14
        assert r["params"]["symbol"] == "HEROMOTOCO"

    def test_rsi_uppercase(self):
        r = classify("RSI 21 INFY")
        assert r["intent"] == "INDICATOR"
        assert r["params"]["indicator"] == "RSI"
        assert r["params"]["period"] == 21
        assert r["params"]["symbol"] == "INFY"

    def test_sma(self):
        r = classify("What is the SMA 50 of TCS?")
        assert r["intent"] == "INDICATOR"
        assert r["params"]["indicator"] == "SMA"
        assert r["params"]["period"] == 50
        assert r["params"]["symbol"] == "TCS"

    def test_sma_full_name(self):
        r = classify("show me simple moving average 20 of RELIANCE")
        assert r["intent"] == "INDICATOR"
        assert r["params"]["indicator"] == "SMA"
        assert r["params"]["period"] == 20

    def test_ema(self):
        r = classify("EMA 9 of WIPRO")
        assert r["intent"] == "INDICATOR"
        assert r["params"]["indicator"] == "EMA"
        assert r["params"]["period"] == 9
        assert r["params"]["symbol"] == "WIPRO"

    def test_ema_full_name(self):
        r = classify("exponential moving average 12 HDFCBANK")
        assert r["intent"] == "INDICATOR"
        assert r["params"]["indicator"] == "EMA"
        assert r["params"]["period"] == 12

    def test_macd(self):
        r = classify("MACD of BAJFINANCE")
        assert r["intent"] == "INDICATOR"
        assert r["params"]["indicator"] == "MACD"
        assert r["params"]["symbol"] == "BAJFINANCE"

    def test_rsi_default_period(self):
        """When no period is specified, RSI should default to 14."""
        r = classify("RSI of NIFTY")
        assert r["intent"] == "INDICATOR"
        assert r["params"]["period"] == 14

    def test_sma_default_period(self):
        r = classify("SMA of SBIN")
        assert r["intent"] == "INDICATOR"
        assert r["params"]["period"] == 20


# ---------------------------------------------------------------------------
# RETRIEVAL intent
# ---------------------------------------------------------------------------

class TestRetrievalClassification:
    def test_price_lookup(self):
        r = classify("what is the price of RELIANCE?")
        assert r["intent"] == "RETRIEVAL"
        assert r["params"]["symbol"] == "RELIANCE"

    def test_ohlc_lookup(self):
        r = classify("show me OHLC of HDFC")
        assert r["intent"] == "RETRIEVAL"

    def test_volume(self):
        r = classify("what is the volume of IDEA today?")
        assert r["intent"] == "RETRIEVAL"

    def test_change(self):
        r = classify("show me the change in TATAMOTORS")
        assert r["intent"] == "RETRIEVAL"


# ---------------------------------------------------------------------------
# RANDOM intent
# ---------------------------------------------------------------------------

class TestRandomClassification:
    def test_random_stocks(self):
        r = classify("give me 5 random stocks")
        assert r["intent"] == "RANDOM"
        assert r["params"]["count"] == 5

    def test_random_symbols(self):
        r = classify("show me 3 random symbols")
        assert r["intent"] == "RANDOM"
        assert r["params"]["count"] == 3

    def test_random_default_count(self):
        r = classify("give me random stocks")
        assert r["intent"] == "RANDOM"
        assert r["params"]["count"] == 5


# ---------------------------------------------------------------------------
# COMPARISON intent
# ---------------------------------------------------------------------------

class TestComparisonClassification:
    def test_vs(self):
        r = classify("WIPRO vs TCS volume")
        assert r["intent"] == "COMPARISON"
        assert "WIPRO" in r["params"]["symbols"]
        assert "TCS" in r["params"]["symbols"]

    def test_compare_keyword(self):
        r = classify("compare HDFC and ICICIBANK")
        assert r["intent"] == "COMPARISON"


# ---------------------------------------------------------------------------
# GENERAL intent
# ---------------------------------------------------------------------------

class TestGeneralClassification:
    def test_general_question(self):
        r = classify("what is the market outlook for today?")
        assert r["intent"] == "GENERAL"

    def test_generic_greeting(self):
        r = classify("hello, what can you do?")
        assert r["intent"] == "GENERAL"
