import unittest
from datetime import datetime, timezone
from ameiva_integrity import session_class, market_bar_integrity, option_quote_integrity


class MarketSessionIntegrityTests(unittest.TestCase):
    def test_regular_bar_only_fresh_during_regular_session(self):
        at = datetime(2026, 12, 16, 15, 0, tzinfo=timezone.utc)
        result = market_bar_integrity("2026-12-16T14:59:00+00:00", at)
        self.assertEqual(result["status"], "FRESH_REGULAR")
        self.assertTrue(result["fresh"])
        self.assertEqual(result["bar_session"], "REGULAR")

    def test_after_hours_bar_never_becomes_fresh(self):
        at = datetime(2026, 12, 16, 21, 56, tzinfo=timezone.utc)
        result = market_bar_integrity("2026-12-16T21:54:00+00:00", at)
        self.assertEqual(result["status"], "AFTER_HOURS")
        self.assertFalse(result["fresh"])

    def test_last_regular_bar_after_close_is_not_a_live_signal(self):
        at = datetime(2026, 12, 16, 21, 1, tzinfo=timezone.utc)
        result = market_bar_integrity("2026-12-16T20:59:00+00:00", at)
        self.assertEqual(result["bar_session"], "REGULAR")
        self.assertEqual(result["status"], "SESSION_NOT_OPEN")
        self.assertFalse(result["fresh"])

    def test_premarket_and_weekend_are_distinct(self):
        self.assertEqual(session_class("2026-12-16T13:00:00+00:00"), "PREMARKET")
        self.assertEqual(session_class("2026-12-19T15:00:00+00:00"), "CLOSED")

    def test_exact_close_is_not_a_live_instant(self):
        self.assertEqual(session_class("2026-12-16T21:00:00+00:00"), "AFTER_HOURS")
        self.assertEqual(session_class("2026-12-16T20:55:00+00:00", 300), "REGULAR")

    def test_early_close_uses_exchange_calendar(self):
        # 2026-11-27 is the US post-Thanksgiving early-close session.
        self.assertEqual(session_class("2026-11-27T18:05:00+00:00"), "AFTER_HOURS")
        result = market_bar_integrity("2026-11-27T17:59:00+00:00",
                                      datetime(2026, 11, 27, 18, 5, tzinfo=timezone.utc))
        self.assertEqual(result["bar_session"], "REGULAR")
        self.assertEqual(result["status"], "SESSION_NOT_OPEN")


class OptionQuoteIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.at = datetime(2026, 12, 16, 15, 0, 2, tzinfo=timezone.utc)
        self.row = {
            "contract_id": "NVDA261218C00120000",
            "underlying": "NVDA",
            "expiry": "2026-12-18",
            "side": "C",
            "strike": "120",
            "quote_at": "2026-12-16T15:00:00+00:00",
            "captured_at": "2026-12-16T15:00:01+00:00",
            "source_id": "test-feed",
            "fingerprint": "sha256:test",
            "bid": "2.00",
            "ask": "2.10",
            "bid_size": "10",
            "ask_size": "12",
            "multiplier": "100",
            "quote_verified": "true",
            "rights_cleared": "true",
            "standard_deliverable": "true",
        }

    def test_valid_metadata_is_still_not_independent_authentication(self):
        result = option_quote_integrity(self.row, self.at)
        self.assertEqual(result["status"], "REPORTED_METADATA_VALID_UNVERIFIED")
        self.assertTrue(result["metadata_valid"])
        self.assertFalse(result["independently_authenticated"])
        self.assertFalse(result["execution_authorized"])
        self.assertAlmostEqual(result["spread_pct"], 4.878, places=2)

    def test_impossible_occ_expiry_is_rejected_without_raising(self):
        result = option_quote_integrity(dict(self.row, contract_id="NVDA261399C00120000"), self.at)
        self.assertFalse(result["metadata_valid"])
        self.assertIn("contract_id_not_standard_OCC", result["invalid_fields"])

    def test_occ_identity_mismatch_is_rejected(self):
        result = option_quote_integrity(dict(self.row, strike="121"), self.at)
        self.assertFalse(result["metadata_valid"])
        self.assertIn("strike_contract_id_mismatch", result["invalid_fields"])

    def test_stale_quote_is_rejected_even_if_report_is_recent(self):
        later = datetime(2026, 12, 16, 15, 1, tzinfo=timezone.utc)
        result = option_quote_integrity(self.row, later)
        self.assertIn("stale_or_future_quote", result["invalid_fields"])

    def test_missing_provenance_is_not_promoted(self):
        row = dict(self.row)
        row.pop("fingerprint")
        result = option_quote_integrity(row, self.at)
        self.assertEqual(result["status"], "MISSING_PROVENANCE")
        self.assertIn("fingerprint", result["missing_fields"])

    def test_after_hours_option_quote_is_rejected(self):
        row = dict(self.row, quote_at="2026-12-16T21:00:00+00:00",
                   captured_at="2026-12-16T21:00:01+00:00")
        later = datetime(2026, 12, 16, 21, 0, 2, tzinfo=timezone.utc)
        result = option_quote_integrity(row, later)
        self.assertIn("outside_regular_option_session", result["invalid_fields"])

    def test_wide_spread_is_rejected(self):
        result = option_quote_integrity(dict(self.row, bid="2.00", ask="2.60"), self.at)
        self.assertIn("spread_above_limit", result["invalid_fields"])

    def test_crossed_market_is_rejected_even_when_provenance_is_missing(self):
        result = option_quote_integrity({"ticker":"NVDA","side":"C","strike":120,
                                         "expiry":"2026-12-18","bid":4,"ask":3}, self.at)
        self.assertEqual(result["status"],"INVALID_QUOTE_METADATA")
        self.assertIn("invalid_bid_ask",result["invalid_fields"])
        self.assertTrue(result["missing_fields"])

    def test_occ_class_share_root_is_normalized(self):
        row = dict(self.row, contract_id="BRK B261218C00100000",
                   underlying="BRK.B", strike="100")
        result = option_quote_integrity(row, self.at)
        self.assertTrue(result["metadata_valid"])
        self.assertFalse(result["independently_authenticated"])



if __name__ == "__main__":
    unittest.main()
