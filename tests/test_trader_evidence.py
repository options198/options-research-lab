import unittest
from trader_evidence import evaluate_claim, net_long_option_pnl
class EvidenceTests(unittest.TestCase):
    def record(self):
        return dict(contract_id="synthetic",source_url="https://example.org",quote_source="fixture",quote_fingerprint="fixture",entry_rule="first quote",exit_rule="next quote",published_at="2026-01-02T14:00:00Z",captured_at="2026-01-02T14:01:00Z",entry_at="2026-01-02T14:02:00Z",exit_at="2026-01-02T14:03:00Z",quote_verified=True,rights_cleared=True,retrospective=False)
    def test_valid_fixture(self):
        a=evaluate_claim(self.record()); self.assertTrue(a["replay_eligible"]); self.assertFalse(a["live_authorized"]); self.assertFalse(a["actual_fill_verified"])
    def test_hindsight(self):
        r=self.record(); r["captured_at"]="2026-01-02T14:04:00Z"; self.assertFalse(evaluate_claim(r)["replay_eligible"])
    def test_missing(self):
        self.assertFalse(evaluate_claim({})["replay_eligible"])
    def test_rights(self):
        r=self.record(); r["rights_cleared"]=False; self.assertFalse(evaluate_claim(r)["replay_eligible"])
    def test_cost(self):
        self.assertAlmostEqual(net_long_option_pnl(1,1),-3.3)
    def test_bad_quote(self):
        with self.assertRaises(ValueError): net_long_option_pnl(float("nan"),1)
