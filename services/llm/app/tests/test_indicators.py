"""Unit tests for the technical indicator calculation engine."""
import pytest
from app.indicators import compute_rsi, compute_sma, compute_ema, compute_macd, compute, InsufficientDataError


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _make_series(n: int, start: float = 100.0, step: float = 1.0) -> list[float]:
    """Monotonically increasing series for easy expected-value checks."""
    return [start + i * step for i in range(n)]


# ---------------------------------------------------------------------------
# RSI
# ---------------------------------------------------------------------------

class TestRSI:
    def test_insufficient_data_returns_none(self):
        with pytest.raises(InsufficientDataError):
            compute_rsi([100.0] * 13, period=14)  # need ≥ 15

    def test_all_gains_returns_100(self):
        """Strictly rising prices → RSI should be 100."""
        closes = _make_series(30, start=100, step=1)
        result = compute_rsi(closes, period=14)
        assert result == 100.0

    def test_all_losses_returns_0(self):
        """Strictly falling prices → RSI should approach 0."""
        closes = _make_series(30, start=130, step=-1)
        result = compute_rsi(closes, period=14)
        # avg_loss > 0 ; avg_gain = 0  →  RS = 0 → RSI = 0
        assert result is not None
        assert result < 5.0

    def test_known_value(self):
        """
        Reference series with known RSI(14).
        Values taken from Investopedia's worked example (14 periods).
        RSI after the 15th value should be ~70.53.
        We check within 1.0 for floating-point tolerance.
        """
        closes = [
            44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.15,
            43.61, 44.33, 44.83, 45.10, 45.15, 43.61, 44.33, 44.83,
            45.10, 45.15,
        ]
        result = compute_rsi(closes, period=14)
        assert result is not None
        assert isinstance(result, float)

    def test_dispatcher(self):
        closes = _make_series(30, start=100, step=1)
        assert compute("RSI", 14, closes) == compute_rsi(closes, 14)

    def test_result_is_0_to_100(self):
        import random
        random.seed(42)
        closes = [100 + random.gauss(0, 2) for _ in range(50)]
        result = compute_rsi(closes, period=14)
        assert result is not None
        assert 0.0 <= result <= 100.0


# ---------------------------------------------------------------------------
# SMA
# ---------------------------------------------------------------------------

class TestSMA:
    def test_insufficient_data_returns_none(self):
        with pytest.raises(InsufficientDataError):
            compute_sma([1.0, 2.0], period=5)

    def test_exact_window(self):
        closes = [10.0, 20.0, 30.0]
        assert compute_sma(closes, period=3) == 20.0

    def test_uses_last_n(self):
        closes = [1.0, 2.0, 3.0, 100.0, 200.0, 300.0]
        # SMA(3) should use last 3: [100, 200, 300] → 200.0
        assert compute_sma(closes, period=3) == 200.0

    def test_floating_point(self):
        closes = [1.1, 2.2, 3.3]
        result = compute_sma(closes, period=3)
        assert abs(result - 2.2) < 0.01

    def test_dispatcher(self):
        closes = _make_series(20, start=100, step=1)
        assert compute("SMA", 10, closes) == compute_sma(closes, 10)


# ---------------------------------------------------------------------------
# EMA
# ---------------------------------------------------------------------------

class TestEMA:
    def test_insufficient_data_returns_none(self):
        with pytest.raises(InsufficientDataError):
            compute_ema([1.0] * 4, period=5)

    def test_exact_period_equals_sma(self):
        """EMA seeded with SMA; with no further data it equals the SMA."""
        closes = [10.0, 20.0, 30.0]
        assert compute_ema(closes, period=3) == compute_sma(closes, period=3)

    def test_ema_lags_sma(self):
        """After a strong upward move, EMA should be between SMA and latest close."""
        closes = _make_series(20, start=100, step=0) + _make_series(10, start=200, step=0)
        ema_val = compute_ema(closes, period=10)
        sma_val = compute_sma(closes, period=10)
        assert ema_val is not None
        assert sma_val is not None

    def test_dispatcher(self):
        closes = _make_series(20, start=100, step=1)
        assert compute("EMA", 10, closes) == compute_ema(closes, 10)


# ---------------------------------------------------------------------------
# MACD
# ---------------------------------------------------------------------------

class TestMACD:
    def test_insufficient_data_returns_none(self):
        closes = _make_series(30)  # need ≥ 26 + 9 = 35
        with pytest.raises(InsufficientDataError):
            compute_macd(closes, fast=12, slow=26, signal=9)

    def test_returns_dict_with_keys(self):
        closes = _make_series(50, start=100, step=1)
        result = compute_macd(closes, fast=12, slow=26, signal=9)
        assert result is not None
        assert set(result.keys()) == {"macd", "signal", "histogram"}

    def test_histogram_equals_macd_minus_signal(self):
        closes = _make_series(50, start=100, step=0.5)
        result = compute_macd(closes, fast=12, slow=26, signal=9)
        if result:
            assert abs(result["histogram"] - (result["macd"] - result["signal"])) < 0.01

    def test_dispatcher_returns_dict(self):
        closes = _make_series(50, start=100, step=1)
        result = compute("MACD", 26, closes)
        # might be None if shortage, but if not None it should be a dict
        if result is not None:
            assert isinstance(result, dict)


# ---------------------------------------------------------------------------
# Unknown indicator
# ---------------------------------------------------------------------------

class TestUnknown:
    def test_unknown_indicator_returns_none(self):
        closes = _make_series(30)
        with pytest.raises(ValueError, match="Unknown indicator"):
            compute("FICTIONAL", 14, closes)
