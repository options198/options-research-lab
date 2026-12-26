"""Causal OHLCV features for Macro Pivot R1; research only, not BSI."""
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from statistics import mean
import unittest


@dataclass(frozen=True)
class Bar:
    closed_at: datetime
    available_at: datetime
    high: float
    low: float
    close: float
    volume: float


def _aware(t):
    return isinstance(t, datetime) and t.utcoffset() is not None


def _slope(values):
    xbar = (len(values) - 1) / 2
    ybar = mean(values)
    return sum((i - xbar) * (v - ybar) for i, v in enumerate(values)) / sum(
        (i - xbar) ** 2 for i in range(len(values)))


def pivot_features(bars, asof, lookback=20):
    """Inputs must be completed, aligned, point-in-time adjusted bars.
    Reject rather than silently fill missing/invalid data. No probabilities.
    The caller must independently verify provenance, calendar and continuity.
    """
    if not _aware(asof) or not isinstance(lookback, int) or lookback < 3:
        raise ValueError("aware asof and lookback >= 3 required")
    bars = list(bars)
    if len(bars) < lookback + 1:
        raise ValueError("insufficient bars")
    previous = None
    for b in bars:
        if not _aware(b.closed_at) or not _aware(b.available_at):
            raise ValueError("timezone required")
        if not b.closed_at <= b.available_at <= asof:
            raise ValueError("future or inconsistent availability")
        if previous is not None and b.closed_at <= previous:
            raise ValueError("bars must be strictly ordered")
        previous = b.closed_at
        if not all(isfinite(v) for v in (b.high, b.low, b.close, b.volume)):
            raise ValueError("nonfinite data")
        if not 0 < b.low <= b.close <= b.high or b.volume < 0:
            raise ValueError("invalid OHLCV")
    prior, current = bars[-lookback-1:-1], bars[-1]
    window = prior + [current]
    if sum(b.volume for b in window) <= 0:
        raise ValueError("no volume evidence")
    support = min(b.low for b in prior)
    resistance = max(b.high for b in prior)
    adl = [0.0]
    for b in window:
        multiplier = (2*b.close-b.high-b.low)/(b.high-b.low) if b.high>b.low else 0.0
        adl.append(adl[-1] + multiplier * b.volume)
    close_slope = _slope([b.close for b in window]) / mean(b.close for b in window)
    adl_slope = _slope(adl[1:]) / mean(b.volume for b in window)
    return {
        "research_only": True, "execution_authorized": False, "decision": "PASS",
        "asof": asof.isoformat(), "lookback": lookback,
        "prior_support": support, "prior_resistance": resistance,
        "support_sweep_reclaim": current.low < support < current.close,
        "resistance_sweep_reject": current.high > resistance > current.close,
        "close_below_support": current.close < support,
        "close_above_resistance": current.close > resistance,
        "close_slope_normalized": close_slope, "adl_slope_normalized": adl_slope,
        "bullish_slope_disagreement": close_slope < 0 < adl_slope,
        "bearish_slope_disagreement": adl_slope < 0 < close_slope,
        "probability": None, "contract_ev": None,
    }


class SyntheticTests(unittest.TestCase):
    def setUp(self):
        from datetime import timedelta, timezone
        self.start = datetime(2025, 1, 1, tzinfo=timezone.utc)
        self.bars = []
        for i, (h,l,c) in enumerate([(15,9,14),(14,8,13),(13,7,12),(12,6,11)]):
            t = self.start + timedelta(days=i)
            self.bars.append(Bar(t,t,h,l,c,100))
        self.asof = self.bars[-1].available_at

    def test_reclaim_and_divergence(self):
        f = pivot_features(self.bars, self.asof, 3)
        self.assertTrue(f["support_sweep_reclaim"])
        self.assertTrue(f["bullish_slope_disagreement"])
        self.assertEqual(f["decision"], "PASS")
        self.assertIsNone(f["probability"])

    def test_future_rejected(self):
        with self.assertRaises(ValueError):
            pivot_features(self.bars, self.bars[-2].available_at, 3)

    def test_duplicate_rejected(self):
        with self.assertRaises(ValueError):
            pivot_features(self.bars[:-1] + [self.bars[-2]], self.asof, 3)

    def test_missing_rejected(self):
        with self.assertRaises(ValueError):
            pivot_features(self.bars[:2], self.asof, 3)


if __name__ == "__main__":
    unittest.main()
