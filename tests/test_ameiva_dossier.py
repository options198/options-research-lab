import unittest
from ameiva_dossier import build
from ameiva_adversarial import review


class DossierTests(unittest.TestCase):
    def test_after_hours_and_unverified_quotes_remain_blocked(self):
        state = {
            "asof": "2026-12-16T21:56:00+00:00",
            "market": {
                "status": "AFTER_HOURS_OBSERVATIONS_ONLY",
                "current_session": {"state": "AFTER_HOURS"},
                "rows": [{"ticker": "MU", "price": 810.9, "change": 9.0,
                          "fresh": False, "session_class": "AFTER_HOURS",
                          "freshness_status": "AFTER_HOURS"}],
            },
            "contracts": {"status": "UNVERIFIED_QUOTES", "rows": [
                {"ticker": "MU", "status": "MISSING_PROVENANCE",
                 "quote_integrity": {"status": "MISSING_PROVENANCE", "metadata_valid": False}}
            ]},
            "tape": {"theses": [], "charts": {}, "sector_breadth": []},
            "research": {},
            "news": {"status": "MISSING_SEC_CAPTURE", "records": []},
            "historical_context": {"status": "MISSING_CONTEXT", "symbols": {}},
            "stream": {"status": "MISSING_STREAM", "feeds": [], "quotes": []},
            "flow": {"status": "MISSING_FLOW", "rows": []},
            "validation": {"registered": 0, "resolved": 0},
            "forecast_validation": {"registered": 0, "resolved": 0},
        }
        dossier = build(state)
        self.assertEqual(dossier["status"], "RESEARCH_DOSSIER_INCOMPLETE")
        self.assertEqual(dossier["decision"], "PASS")
        self.assertTrue(any("regular-session" in x.lower() for x in dossier["blockers"]))
        self.assertTrue(any("quote metadata" in x.lower() for x in dossier["blockers"]))
        self.assertFalse(dossier["source_inventory"]["market"]["fresh_regular"])
        self.assertIsNone(dossier["hypothesis_review"][0]["probabilities"])
        self.assertEqual(dossier["hypothesis_review"][0]["symbol"], "MU")
        self.assertTrue(dossier["audit"]["sha256"])

    def test_adversarial_review_creates_countercase_for_missing_symbol(self):
        dossier = build({"asof": "2026-12-16T15:00:00+00:00"})
        result = review("Analyze NVDA", {"symbols": ["NVDA"], "tools": ["market", "charts"]}, dossier)
        self.assertEqual(result["decision"], "PASS")
        self.assertEqual(result["hypotheses"][0]["symbol"], "NVDA")
        self.assertTrue(result["hypotheses"][0]["bull_case_evidence"])
        self.assertTrue(result["hypotheses"][0]["bear_case_evidence"])
        self.assertFalse(result["model_used"])
        self.assertFalse(result["trade_authorized"])
        self.assertEqual([x["step"] for x in result["trace"]][-1], "DECISION")


if __name__ == "__main__":
    unittest.main()
