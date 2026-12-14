import unittest
from catalyst_integration import ResearchPolicy, research_run, worst_weighted_pnl
from test_catalyst_engine import fixture

class IntegrationTests(unittest.TestCase):
    def test_joint_pipeline(self):
        r=research_run(*fixture())
        self.assertEqual(len(r["valuation_features"]),3)
        self.assertEqual(len(r["ranked"]),4)
        self.assertFalse(r["live_authorized"])
        self.assertEqual(r["decision"],"PASS")
        for q in r["ranked"]:
            self.assertLessEqual(q["robust_ev"],q["scenario_ev"]+1e-8)
    def test_mass_transfer(self):
        self.assertAlmostEqual(worst_weighted_pnl([-100,100],[.5,.5],.15),-30)
    def test_zero_transfer(self):
        self.assertAlmostEqual(worst_weighted_pnl([-100,100],[.5,.5],0),0)
    def test_bad_distribution(self):
        with self.assertRaises(ValueError): worst_weighted_pnl([1,2],[.2,.2],.1)
    def test_premium_budget(self):
        r=research_run(*fixture(),policy=ResearchPolicy(max_premium_risk=1))
        self.assertFalse(r["research_candidates"])
        self.assertTrue(all("premium_budget" in q["r2_rejection_reasons"] for q in r["ranked"]))
    def test_bad_policy(self):
        with self.assertRaises(ValueError): research_run(*fixture(),policy=ResearchPolicy(weight_transfer=-1))
    def test_unverified_claim(self):
        r=research_run(*fixture(),claim={})
        self.assertFalse(r["claim_evidence"]["replay_eligible"])
        self.assertFalse(r["research_candidates"])
    def test_duplicate_scenario(self):
        e,m,s,q=fixture();s[1]["name"]=s[0]["name"]
        with self.assertRaises(ValueError): research_run(e,m,s,q)
