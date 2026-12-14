import copy, math, unittest
from datetime import timedelta
from empirical_contract import research_rank, weighted_quantile
from catalyst_engine import option_value
from catalyst_integration import ResearchPolicy
from event_forecast import stamp
from test_event_forecast import fixture

def setup():
    rows=fixture(100); q=rows[-1]; at=stamp(q["decision_at"])
    prev=(at-timedelta(seconds=5)).isoformat()
    evidence=dict(source_id="fixture",fingerprint="synthetic",published_at=prev,captured_at=prev,
                  quote_at=prev,quote_verified=True,rights_cleared=True)
    market=dict(evidence,symbol=q["issuer"],decision_at=q["decision_at"],spot=100,rate=.04,dividend_yield=0)
    options=[]
    for k,side in [(95,"P"),(100,"P"),(100,"C"),(105,"C")]:
        mid=option_value(100,k,14/365,.4,.04,0,side)
        options.append(dict(evidence,id=f"{side}{k}",symbol=q["issuer"],side=side,strike=k,
            expires_at=(at+timedelta(days=14)).isoformat(),multiplier=100,standard_deliverable=True,
            iv_valid=True,iv=.4,bid=mid-.03,ask=mid+.03,bid_size=10,ask_size=10))
    return rows,q,market,options

class BridgeTests(unittest.TestCase):
    def test_pairing_and_units(self):
        r=research_rank(*setup(),1440)
        self.assertEqual(len(r["ranked"]),4)
        for option in r["ranked"]:
            for p,f in zip(option["paths"],r["forecast"]["paths"]):
                self.assertEqual(p["event_id"],f["event_id"])
                self.assertAlmostEqual(p["future_spot"],100*math.exp(f["log_return"]))
                self.assertAlmostEqual(p["future_iv"],.4+f["iv_change"])
    def test_joint_stress(self):
        r=research_rank(*setup(),1440)
        for x in r["ranked"]:
            self.assertLessEqual(x["joint_stress_ev"],x["execution_stress_ev"]+1e-8)
            self.assertLessEqual(x["execution_stress_ev"],x["empirical_ev"]+1e-8)
    def test_pass_always(self):
        r=research_rank(*setup(),60)
        self.assertEqual(r["decision"],"PASS");self.assertFalse(r["live_authorized"])
        self.assertFalse(r["calibrated"]);self.assertFalse(r["session_validated"])
    def test_label_not_used(self):
        a,q,m,c=setup();r=research_rank(a,q,m,c,60);q["outcomes"]={}
        self.assertEqual(r,research_rank(a,q,m,c,60))
    def test_missing_history(self):
        a,q,m,c=setup();r=research_rank(a[:10],q,m,c,60)
        self.assertEqual(r["status"],"NO_FORECAST");self.assertFalse(r["ranked"])
    def test_wrong_symbol(self):
        a,q,m,c=setup();m["symbol"]="OTHER"
        with self.assertRaises(ValueError): research_rank(a,q,m,c,60)
    def test_snapshot_rights(self):
        a,q,m,c=setup();m["rights_cleared"]=False
        with self.assertRaises(ValueError): research_rank(a,q,m,c,60)
    def test_timestamp_skew(self):
        a,q,m,c=setup();c[0]["quote_at"]=(stamp(m["decision_at"])-timedelta(seconds=45)).isoformat()
        self.assertEqual(len(research_rank(a,q,m,c,60)["rejected"]),1)
    def test_expiry(self):
        a,q,m,c=setup();c[0]["expires_at"]=(stamp(m["decision_at"])+timedelta(hours=1)).isoformat()
        self.assertEqual(len(research_rank(a,q,m,c,60)["rejected"]),1)
    def test_duplicate_rejected_both(self):
        a,q,m,c=setup();c.append(copy.deepcopy(c[0]))
        self.assertEqual(len(research_rank(a,q,m,c,60)["rejected"]),2)
    def test_premium_budget(self):
        r=research_rank(*setup(),60,policy=ResearchPolicy(max_premium_risk=1))
        self.assertFalse(r["research_candidates"])
        self.assertTrue(all("premium_budget" in x["rejection_reasons"] for x in r["ranked"]))
    def test_quantile(self):
        self.assertEqual(weighted_quantile([10,-5],[.9,.1],.1),-5)
    def test_rank_order(self):
        r=research_rank(*setup(),60);x=[a["joint_stress_return"] for a in r["ranked"]]
        self.assertEqual(x,sorted(x,reverse=True))
    def test_invalid_iv_path(self):
        a,q,m,c=setup()
        for row in a:
            row["outcomes"]["60"]["iv_change"]=-.9
        r=research_rank(a,q,m,c,60)
        self.assertEqual(len(r["rejected"]),4);self.assertFalse(r["research_candidates"])
    def test_full_risk_bound(self):
        r=research_rank(*setup(),1440)
        for x in r["ranked"]:
            self.assertTrue(all(p["pnl"]>=-x["full_premium_and_fees_at_risk"]-1e-8 for p in x["paths"]))
