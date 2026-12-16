import unittest
from data_quality_contract_r1 import classify_quote

class QuoteContractTests(unittest.TestCase):
    def row(self, **overrides):
        r = dict(source_id="synthetic-fixture", contract_id="XYZ260116C00100000",
                 feed_kind="OPRA_REALTIME", quote_at="2026-12-16T15:00:00Z",
                 received_at="2026-12-16T15:00:00.010Z",
                 captured_at="2026-12-16T15:00:00.020Z",
                 bid=2.10, ask=2.20, bid_size=10, ask_size=12)
        r.update(overrides)
        return r
    def test_fresh_declared_realtime_is_research_only(self):
        r = classify_quote(self.row(), "2026-12-16T15:00:01Z")
        self.assertEqual(r["status"], "DECLARED_REALTIME_FRESH")
        self.assertFalse(r["execution_eligible"])
    def test_stale_realtime_not_current(self):
        r = classify_quote(self.row(), "2026-12-16T15:00:10Z")
        self.assertEqual(r["status"], "STALE_REALTIME")
    def test_delayed_never_current(self):
        r = classify_quote(self.row(feed_kind="OPRA_DELAYED"), "2026-12-16T15:00:01Z")
        self.assertEqual(r["status"], "DELAYED_CONTEXT")
    def test_indicative_never_current(self):
        r = classify_quote(self.row(feed_kind="INDICATIVE"), "2026-12-16T15:00:01Z")
        self.assertEqual(r["status"], "INDICATIVE_CONTEXT")
    def test_naive_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            classify_quote(self.row(quote_at="2026-12-16T15:00:00"), "2026-12-16T15:00:01Z")
    def test_future_capture_rejected(self):
        with self.assertRaises(ValueError):
            classify_quote(self.row(captured_at="2026-12-16T15:00:02Z"), "2026-12-16T15:00:01Z")
    def test_crossed_market_rejected(self):
        with self.assertRaises(ValueError):
            classify_quote(self.row(bid=2.30, ask=2.20), "2026-12-16T15:00:01Z")
    def test_zero_size_not_current(self):
        r = classify_quote(self.row(bid_size=0), "2026-12-16T15:00:01Z")
        self.assertEqual(r["status"], "MISSING_SIZE")
        self.assertFalse(r["execution_eligible"])
    def test_invalid_age_threshold_rejected(self):
        with self.assertRaises(ValueError):
            classify_quote(self.row(), "2026-12-16T15:00:01Z", max_age_seconds=-1)
    def test_execution_never_authorized(self):
        for kind in ("OPRA_REALTIME", "OPRA_DELAYED", "INDICATIVE", "END_OF_DAY"):
            r = classify_quote(self.row(feed_kind=kind), "2026-12-16T15:00:01Z")
            self.assertFalse(r["execution_eligible"])

if __name__ == "__main__":
    unittest.main()
