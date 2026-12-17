import unittest
from ameiva_holdout import check_windows,score_frozen

class HoldoutTests(unittest.TestCase):
    def test_rejects_overlapping_dates(self):
        with self.assertRaises(ValueError):
            check_windows(["2024-01-01"],["2024-01-01"])
    def test_rejects_development_period(self):
        with self.assertRaises(ValueError):
            check_windows(["2022-01-01"],["2022-12-01"])
    def test_distinct_windows(self):
        check_windows(["2022-12-30"],["2023-01-03"])
    def test_unresolved_is_not_a_win(self):
        choices={k:[("2024-01-02","C")] for k in ("ridge","calls","puts","momentum","reversal")}
        result=score_frozen(choices,{"2024-01-02":{"C":{"status":"UNRESOLVED_EXIT"}}})
        self.assertEqual(result["ridge"]["unresolved"],1)
        self.assertIsNone(result["ridge"]["mean_pnl_per_slot"])
