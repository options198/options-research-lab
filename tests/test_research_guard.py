import unittest
from research_guard import check
class GuardTests(unittest.TestCase):
    def test_conflict(self):
        r=check('call',.4,.6,100,100,'ATM');self.assertIn('direction_probability_conflict',r['reasons']);self.assertFalse(r['live_authorized'])
    def test_drift(self): self.assertIn('entry_moneyness_drift',check('put',.4,.6,102,104,'ITM')['reasons'])
    def test_consistent(self): self.assertEqual(check('put',.4,.6,102,100,'ITM')['status'],'RESEARCH_ONLY')
    def test_invalid(self):
        with self.assertRaises(ValueError): check('put',.8,.8,100,100,'ATM')
    def test_no_flip(self): self.assertEqual(check('put',.7,.3,100,100,'ATM')['status'],'PASS')
