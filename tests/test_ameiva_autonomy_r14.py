import tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from ameiva_shadow_r14 import capture,score,cohorts
from ameiva_option_stream_r14 import configuration

END=datetime(2026,12,16,15,0,tzinfo=timezone.utc)
AT=END+timedelta(seconds=2)
TARGET=END+timedelta(minutes=15)
def row(s,sector,spot=100,m5=.4,m15=.8):
    return {"Ticker":s,"Sector":sector,"Price":spot,"5m_%":m5,"15m_%":m15,"Gap_%":2,"Intraday_%":1,
            "Bar_Time_CT":(END-timedelta(minutes=1)).isoformat()}
def inputs():
    return [row("SPY","MARKET",100,.1,.2),row("QQQ","MARKET",100,.1,.2),row("CRWV","AI_INFRA")]

class ShadowTests(unittest.TestCase):
    def test_frozen_and_exact_target(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(capture(d,inputs(),{},AT)["frozen_cohorts"],1)
            self.assertEqual(capture(d,inputs(),{},AT)["frozen_cohorts"],0)
            self.assertEqual(score(d,AT)["counts"]["unresolved_slots"],1)
            wrong={"CRWV":{TARGET:(100,101,99,101,1)}}
            self.assertEqual(capture(d,[],wrong,TARGET+timedelta(minutes=1))["resolved_cohorts"],0)
            exact={"CRWV":{TARGET-timedelta(minutes=1):(100,101,99,101,1)}}
            self.assertEqual(capture(d,[],exact,TARGET+timedelta(minutes=1))["resolved_cohorts"],1)
            r=score(d,TARGET+timedelta(minutes=1))
            self.assertEqual(r["counts"]["resolved_slots"],1)
            self.assertAlmostEqual(r["day_balanced_brier"]["neutral"],.25)
            self.assertAlmostEqual(r["day_balanced_brier"]["momentum"],.16)
            self.assertFalse(r["adaptive_selection_authorized"])
    def test_no_future_or_duplicate_or_unaligned_cohort(self):
        self.assertEqual(list(cohorts(inputs(),END-timedelta(seconds=1))),[])
        self.assertEqual(list(cohorts(inputs()+[row("CRWV","AI_INFRA")],AT)),[])
        r=inputs();r[1]["Bar_Time_CT"]=(END-timedelta(minutes=2)).isoformat()
        self.assertEqual(list(cohorts(r,AT)),[])
        self.assertEqual(list(cohorts(inputs(),END+timedelta(minutes=3))),[])
    def test_future_outcome_not_scored(self):
        with tempfile.TemporaryDirectory() as d:
            capture(d,inputs(),{},AT)
            capture(d,[],{"CRWV":{TARGET-timedelta(minutes=1):(100,101,99,101,1)}},TARGET)
            self.assertEqual(score(d,AT)["counts"].get("resolved_slots",0),0)
    def test_stream_opt_in_and_identity(self):
        self.assertIsNone(configuration({},AT))
        e={"AMEIVA_ENABLE_OPTION_STREAM":"1","AMEIVA_OPTION_STREAM_EXISTING_RIGHTS":"1",
           "AMEIVA_OPTION_STREAM_FEED":"opra","APCA_API_KEY_ID":"fixture","APCA_API_SECRET_KEY":"fixture",
           "AMEIVA_OPTION_STREAM_CONTRACTS":"CRWV261218C00047000"}
        self.assertEqual(configuration(e,AT),("opra",["CRWV261218C00047000"]))
        for key,value in (("AMEIVA_OPTION_STREAM_EXISTING_RIGHTS","0"),("AMEIVA_OPTION_STREAM_CONTRACTS","CRWV261215C00047000"),("AMEIVA_OPTION_STREAM_CONTRACTS","CRWV261218C00047000,CRWV261218C00047000")):
            with self.assertRaises(ValueError):configuration(dict(e,**{key:value}),AT)
if __name__=="__main__":unittest.main()
