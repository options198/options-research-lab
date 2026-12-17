import unittest
from datetime import datetime,timedelta,timezone
from ameiva_paired_audit import audit,run

class PairedAuditTests(unittest.TestCase):
    def rows(self,n):
        at=datetime(2025,1,1,tzinfo=timezone.utc)
        return [{"id":str(i),"decision_at":(at+timedelta(days=i)).isoformat(),
                 "scores":{"unconditional":{"brier":.4,"crps":.2},
                           "price_only":{"brier":.3,"crps":.15},
                           "catalyst":{"brier":.2,"crps":.1}}} for i in range(n)]
    def test_insufficient_data_never_promotes(self):
        r=audit(self.rows(10),replicates=100)
        self.assertEqual(r["status"],"INSUFFICIENT_COMMON_DAYS")
        self.assertFalse(r["promotion_authorized"])
    def test_constant_fixture_and_repeatability(self):
        rows=self.rows(60)
        r=audit(rows,replicates=100)
        self.assertEqual(r,audit(rows,replicates=100))
        self.assertAlmostEqual(r["comparisons"]["catalyst:brier"]["mean_daily_loss_improvement"],.2)
        self.assertTrue(r["comparisons"]["catalyst:brier"]["positive_lower_bound"])
        self.assertFalse(r["independent_validation"])
    def test_pass_counts_and_duplicate_rejection(self):
        rows=self.rows(60)
        rows[0].pop("scores")
        r=audit(rows,replicates=100)
        self.assertEqual(r["excluded_cases"],1)
        self.assertEqual(r["common_days"],59)
        with self.assertRaises(ValueError):audit(rows+[rows[0]],replicates=100)
    def test_missing_panel_is_not_profit(self):
        r=run([],test_start="2025-01-01T00:00:00Z",test_end="2025-03-01T00:00:00Z",horizon=60,data_kind="SYNTHETIC")
        self.assertEqual(r["common_cases"],0)
        self.assertFalse(r["promotion_authorized"])
