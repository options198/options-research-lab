import unittest
from datetime import datetime,timezone,timedelta
from astronaut_outlier_fingerprint_r2 import fingerprint
from ameiva_trader_intelligence_r2 import analyze
from astronaut_outlier_eod_r2 import select_pair,return_proxy,summarize

T=datetime(2026,1,15,15,tzinfo=timezone.utc)
def s(**over):
    v=dict(spot=105,vwap=102,opening_high=104,opening_low=99,m5_pct=.5,m15_pct=1,
           relative_5m_pp=.2,relative_15m_pp=.4,gap_pct=-1,surprise_signed=.1,fair_value_gap_pct=5,
           breadth_fraction_up=.7,volatility_change_pct=-1)
    v.update(over)
    return {"symbol":"SPY","asof":T.isoformat(),"session":"REGULAR","session_validated":True,
            "benchmark_aligned":True,"facts":{k:{"value":x,"available_at":T.isoformat(),"source":"fixture","verified":True} for k,x in v.items()}}
def q(name,expiry,strike,ask,bid=None):
    return (name,expiry,"C",strike,100,ask*.95 if bid is None else bid,ask,5,5)
class TestR2(unittest.TestCase):
    def test_continuation(self):
        a=fingerprint(s());self.assertIn("BULLISH_CONTINUATION",a["setup_hypotheses"]);self.assertIn("POSITIVE_SURPRISE_REPRICING",a["setup_hypotheses"]);self.assertFalse(a["execution_authorized"])
    def test_future(self):
        a=s();a["facts"]["spot"]["available_at"]=(T+timedelta(seconds=1)).isoformat();self.assertEqual(fingerprint(a)["status"],"WAIT_DATA")
    def test_stale(self):
        a=s();a["facts"]["m5_pct"]["available_at"]=(T-timedelta(minutes=6)).isoformat();self.assertEqual(fingerprint(a)["status"],"WAIT_DATA")
    def test_unverified(self):
        a=s();a["facts"]["vwap"]["verified"]=False;self.assertIn("vwap",fingerprint(a)["missing"])
    def test_missing_event_not_claimed(self):
        a=s();del a["facts"]["surprise_signed"];self.assertNotIn("POSITIVE_SURPRISE_REPRICING",fingerprint(a)["setup_hypotheses"])
    def test_index_downside(self):
        a=fingerprint(s(spot=98,m5_pct=-.5,m15_pct=-1,relative_5m_pp=-.2,relative_15m_pp=-.4,breadth_fraction_up=.2,volatility_change_pct=4))
        self.assertIn("INDEX_DOWNSIDE_BREADTH_VOLATILITY",a["setup_hypotheses"])
    def test_session(self):
        a=s();a["session"]="PREMARKET";self.assertEqual(fingerprint(a)["status"],"WAIT_DATA")
    def test_mixed_no_match(self):
        self.assertEqual(fingerprint(s(spot=102))["status"],"NO_MATCH")
    def test_integration_opt_in(self):
        a=analyze({"rows":[],"outlier_snapshots":[s()]})
        self.assertIn("BULLISH_CONTINUATION",a["outlier_fingerprints"][0]["setup_hypotheses"])
        self.assertEqual(a["decision"],"PASS")
    def test_legacy_unchanged(self):
        self.assertNotIn("outlier_fingerprints",analyze({"rows":[]}))
    def test_malformed(self):
        self.assertEqual(fingerprint(None)["status"],"WAIT_DATA")
        a=analyze({"rows":[],"outlier_snapshots":"bad"})
        self.assertEqual(a["outlier_fingerprints"],[])
    def test_expiry_pair_frozen(self):
        xs=[q("A","2022-10-07",100,1.2),q("B","2022-10-14",100,2.4)]
        self.assertEqual(select_pair(xs,"2022-10-03","2022-10-04","2022-10-05","C","H01"),("A","B"))
    def test_premium_pair_same_expiry(self):
        xs=[q("A","2022-10-14",101,.8),q("B","2022-10-14",100,1.2),q("C","2022-10-21",101,1.2)]
        self.assertEqual(select_pair(xs,"2022-10-03","2022-10-04","2022-10-05","C","H03"),("A","B"))
    def test_missing_and_zero(self):
        self.assertIsNone(return_proxy(q("A","2022-10-14",100,1.2),None,.01))
        self.assertEqual(return_proxy(q("A","2022-10-14",100,1.2),q("A","2022-10-14",100,.1,0),.01),-1)
    def test_unresolved_not_counted(self):
        a=summarize([{"status":"UNRESOLVED_PAIR"}]);self.assertEqual(a["resolved"],0);self.assertIsNone(a["candidate_mean_net_pct"])

if __name__=="__main__":unittest.main()
