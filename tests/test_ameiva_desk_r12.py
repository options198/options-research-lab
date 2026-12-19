import unittest
from copy import deepcopy
from datetime import datetime,timezone,timedelta
from ameiva_desk_r12 import build,current_alerts,news_for

AT=datetime(2026,12,16,16,0,tzinfo=timezone.utc)

def sample():
    q=dict(contract_id="NVDA261218C00120000",underlying="NVDA",expiry="2026-12-18",side="C",strike=120,
           multiplier=100,standard_deliverable=True,quote_verified=True,rights_cleared=True,bid=2,ask=2.1,
           quote_at=AT.isoformat(),captured_at=AT.isoformat(),source_id="fixture",fingerprint="synthetic",bid_size=10,ask_size=12)
    c=dict(contract_id=q["contract_id"],side="C",strike=120,expires_at="2026-12-18T21:00:00Z",quote=q,
           passes_cross_model_review=True,passes_provisional_model_filters=True,decision="PASS",
           modeled_net_ev=15,joint_stress_ev=3,full_premium_and_fees_at_risk=212)
    p=dict(symbol="NVDA",decision_at=AT.isoformat(),data_kind="PROSPECTIVE_RESEARCH",decision="PASS",live_authorized=False,
           horizons={"60":{"target_at":"2026-12-16T17:00:00Z","model_review":{"status":"DIRECTIONALLY_ALIGNED","direction":"UP"},"contracts":[c]}})
    return {"research":{"decision_packet":{"result":p}}}

class DeskTests(unittest.TestCase):
    def test_current_research_only(self):
        r=current_alerts(sample(),AT)
        self.assertEqual(len(r),1)
        self.assertEqual(r[0]["decision"],"PASS")
        self.assertFalse(r[0]["execution_authorized"])
        self.assertEqual(r[0]["valid_until"],(AT+timedelta(seconds=5)).isoformat())
        self.assertEqual(current_alerts(sample(),AT+timedelta(seconds=6)),[])
    def test_never_alert_cached_conflict_or_raw(self):
        for change in ("cached","conflict","cross_model","wrong_underlying","synthetic","invalid_quote"):
            s=sample();w=s["research"]["decision_packet"];p=w["result"];h=p["horizons"]["60"];c=h["contracts"][0]
            if change=="cached":w["cached"]=True
            elif change=="conflict":h["model_review"]["direction"]="DOWN"
            elif change=="cross_model":c["passes_cross_model_review"]=False
            elif change=="wrong_underlying":c["quote"]["underlying"]="AMD"
            elif change=="synthetic":p["data_kind"]="SYNTHETIC"
            elif change=="invalid_quote":c["quote"]["ask"]=1
            self.assertEqual(current_alerts(s,AT),[],change)
        self.assertEqual(build({"contracts":{"rows":[{"ticker":"CRWV","ask":1}]}},AT)["alerts"],[])
    def test_news_chronology_and_link_safety(self):
        title="Company announces financing"
        a=dict(headline=title,published_at=AT.isoformat(),publisher="fixture",url="javascript:alert(1)")
        r=news_for({"headlines":[a,a,dict(a,published_at=(AT+timedelta(seconds=1)).isoformat()),dict(a,published_at=(AT-timedelta(days=8)).isoformat())]},AT)
        self.assertEqual(len(r),1)
        self.assertEqual(r[0]["category"],"FINANCING")
        self.assertIsNone(r[0]["url"])
    def test_duplicate_market_rows_not_silently_selected(self):
        s={"market":{"rows":[{"ticker":"CRWV","price":10},{"ticker":"CRWV","price":11}]},"historical_context":{"symbols":{"CRWV":{}}}}
        self.assertIsNone(build(s,AT)["symbols"]["CRWV"]["market"])
    def test_empty_desk(self):
        r=build({},AT)
        self.assertEqual(r["symbols"],{})
        self.assertEqual(r["decision"],"PASS")
        self.assertFalse(r["independent_profitability"])

if __name__=="__main__":unittest.main()
