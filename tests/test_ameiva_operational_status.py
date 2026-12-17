import unittest
from ameiva_operational_status import build

class OperationalStatusTests(unittest.TestCase):
    def test_chart_coverage_and_signal_eligibility_are_separate(self):
        status = build({"current_session":{"state":"AFTER_HOURS"}}, {},
                       {"charts":{"QQQ":{"bars":[{"end_at":"2026-12-16T21:00:00Z"}],
                         "status":"PASS","signal_eligible":False,"reason":"stale completed bars"}}},
                       {}, {}, bundle_present=False, worker={})
        self.assertEqual(status["charts"]["symbols_with_bars"],1)
        self.assertEqual(status["charts"]["signal_eligible"],0)
        self.assertFalse(status["execution_authorized"])

    def test_counts_metadata_failures_without_promoting_rows(self):
        row={"quote_integrity":{"missing_fields":["quote_at","quote_at"],"invalid_fields":["stale_or_future_quote"]}}
        status=build({}, {"rows":[row,row]}, {}, {}, {}, bundle_present=False,worker={"active":True})
        self.assertEqual(status["options"]["missing_field_counts"],{"quote_at":2})
        self.assertEqual(status["options"]["metadata_valid"],0)
        self.assertTrue(status["validation"]["worker_active"])
        self.assertEqual(status["validation"]["registered_forecasts"],0)
        self.assertEqual(status["decision"],"PASS")
