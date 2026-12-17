import hashlib
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from ameiva_validation import freeze_forecasts, evaluate_forecasts, raw


class ForecastValidationTests(unittest.TestCase):
    def fixture(self):
        decision = datetime(2026, 12, 16, 15, 0, tzinfo=timezone.utc)
        target = decision + timedelta(hours=1)
        bundle = {
            "data_kind": "PROSPECTIVE_RESEARCH",
            "query": {"issuer": "NVDA", "id": "NVDA_EVENT_1", "horizon_basis": "XNYS_REGULAR_TRADING_MINUTES_V1"},
            "market": {
                "symbol": "NVDA", "spot": 100.0,
                "quote_at": (decision - timedelta(seconds=1)).isoformat(),
                "captured_at": decision.isoformat(), "source_id": "synthetic-test",
                "fingerprint": "entry-fingerprint", "quote_verified": True,
                "rights_cleared": True,
            },
        }
        modes = {}
        for mode in ("unconditional", "price_only", "catalyst"):
            modes[mode] = {"result": {
                "status": "RESEARCH_DISTRIBUTION",
                "target_at": target.isoformat(),
                "matched_days": 35,
                "mean_log_return": 0.01,
                "up_weight": 0.6,
                "log_return_quantiles": {"0.1": -0.02, "0.5": 0.01, "0.9": 0.03},
                "paths": [
                    {"log_return": -0.02, "weight": 0.2},
                    {"log_return": 0.0, "weight": 0.2},
                    {"log_return": 0.01, "weight": 0.2},
                    {"log_return": 0.02, "weight": 0.2},
                    {"log_return": 0.03, "weight": 0.2},
                ],
            }}
        report = {
            "data_kind": "PROSPECTIVE_RESEARCH", "decision": "PASS",
            "decision_at": decision.isoformat(), "symbol": "NVDA",
            "event_id": "NVDA_EVENT_1",
            "input_sha256": hashlib.sha256(raw(bundle)).hexdigest(),
            "engines": {"historical_forecast": {"60": modes}},
        }
        return decision, target, bundle, report

    def test_freeze_is_immutable_and_idempotent(self):
        decision, target, bundle, report = self.fixture()
        with tempfile.TemporaryDirectory() as root:
            first = freeze_forecasts(root, report, bundle, decision)
            second = freeze_forecasts(root, report, bundle, decision)
            self.assertEqual(first, second)
            result = evaluate_forecasts(root, [], decision)
            self.assertEqual(result["registered"], 1)
            self.assertEqual(result["resolved"], 0)

    def test_mismatched_horizon_target_rejected(self):
        decision,target,bundle,report=self.fixture()
        report["engines"]["historical_forecast"]["60"]["catalyst"]["result"]["target_at"]=(target+timedelta(minutes=1)).isoformat()
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaisesRegex(ValueError,"exchange clock"):
                freeze_forecasts(root,report,bundle,decision)

    def test_forecasts_compare_to_unconditional_baseline(self):
        decision, target, bundle, report = self.fixture()
        with tempfile.TemporaryDirectory() as root:
            freeze_forecasts(root, report, bundle, decision)
            observation = {
                "symbol": "NVDA",
                "quote_at": (target + timedelta(seconds=1)).isoformat(),
                "captured_at": (target + timedelta(seconds=2)).isoformat(),
                "bid": 101.0, "ask": 101.1, "bid_size": 10, "ask_size": 12,
                "source_id": "synthetic-outcome",
            }
            result = evaluate_forecasts(root, [observation], target + timedelta(seconds=3))
            self.assertEqual(result["resolved"], 1)
            row = result["rows"][0]
            self.assertEqual(row["status"], "RESOLVED_HYPOTHETICAL_QUOTE_PROXY")
            self.assertIn("unconditional", row["scores"])
            self.assertIn("catalyst", row["vs_unconditional"])
            self.assertEqual(result["common_sample_count"],1)
            self.assertEqual(result["paired_comparisons_vs_unconditional"]["catalyst"]["n_common"],1)
            self.assertFalse(result["independent_profitability_verified"])
            self.assertFalse(result["actual_fills"])

    def test_ambiguous_and_missing_outcomes_do_not_become_wins(self):
        decision, target, bundle, report = self.fixture()
        with tempfile.TemporaryDirectory() as root:
            freeze_forecasts(root, report, bundle, decision)
            base = {
                "symbol": "NVDA",
                "quote_at": (target + timedelta(seconds=1)).isoformat(),
                "captured_at": (target + timedelta(seconds=2)).isoformat(),
                "bid": 101.0, "ask": 101.1, "bid_size": 10, "ask_size": 12,
                "source_id": "source-a",
            }
            ambiguous = dict(base, source_id="source-b", bid=100.5)
            result = evaluate_forecasts(root, [base, ambiguous], target + timedelta(seconds=3))
            self.assertEqual(result["rows"][0]["status"], "AMBIGUOUS_OUTCOME_QUOTE")
            missing = evaluate_forecasts(root, [], target + timedelta(seconds=3))
            self.assertEqual(missing["rows"][0]["status"], "MISSING_OUTCOME_QUOTE")
            self.assertEqual(missing["resolved"], 0)


if __name__ == "__main__":
    unittest.main()
