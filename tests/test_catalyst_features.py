import unittest
from catalyst_features import revision_features, expiry_break_even

class CatalystFeatureTests(unittest.TestCase):
    def test_repricing(self):
        f = revision_features(old_eps=8,new_eps=10,multiple=25,spot_before=200,spot_now=220)
        self.assertAlmostEqual(f["eps_revision"],.25)
        self.assertAlmostEqual(f["stock_reaction"],.10)
        self.assertAlmostEqual(f["remaining_valuation_gap"],250/220-1)
    def test_downward(self):
        f = revision_features(old_eps=10,new_eps=8,multiple=25,spot_before=250,spot_now=240)
        self.assertLess(f["remaining_valuation_gap"],0)
    def test_bad_eps(self):
        with self.assertRaises(ValueError):
            revision_features(old_eps=0,new_eps=10,multiple=25,spot_before=200,spot_now=220)
    def test_nan(self):
        with self.assertRaises(ValueError):
            revision_features(old_eps=8,new_eps=float("nan"),multiple=25,spot_before=200,spot_now=220)
    def test_break_even(self):
        self.assertAlmostEqual(expiry_break_even(strike=100,ask=2,side="call"),102.013)
        self.assertAlmostEqual(expiry_break_even(strike=100,ask=2,side="put"),97.987)
    def test_bad_side(self):
        with self.assertRaises(ValueError):
            expiry_break_even(strike=100,ask=2,side="unknown")
