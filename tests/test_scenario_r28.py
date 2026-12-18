import json,math,tempfile,unittest
from datetime import datetime,date,timedelta,timezone
from zoneinfo import ZoneInfo
from ameiva_scenario_r28 import analogs,scenario,MIN_SAMPLES,MIN_CONDITIONAL,ScenarioMonitor
from ameiva_live_capture_r27 import contract_metadata,snapshot_spots,rotating_symbols
UTC=timezone.utc
ET=ZoneInfo("America/New_York")
def bounds(d):
    return (datetime.combine(d,datetime.min.time(),ET).replace(hour=9,minute=30).astimezone(UTC),datetime.combine(d,datetime.min.time(),ET).replace(hour=16).astimezone(UTC))
def hist():
    h={}
    for k in range(44):
        d=date(2026,10,1)+timedelta(days=k);b=bounds(d)
        h[d]={b[0]+timedelta(minutes=5*i):(100,100.0+(.25 if i>=60 and k%2==0 else -.25 if i>=60 else 0)) for i in range(78)}
    return h

class ScenarioTests(unittest.TestCase):
    def test_nonoverlap_and_exclude_today(self):
        h=hist();at=datetime(2026,11,15,16,tzinfo=UTC)
        a,c=analogs(h,at,60,1,0,0,bounds,lambda d:d+timedelta(days=1))
        self.assertGreaterEqual(len(a),MIN_SAMPLES);self.assertGreaterEqual(len(c),MIN_CONDITIONAL)
        all_days=[r[k] for r in a for k in ("entry_day","target_day")]
        self.assertEqual(len(all_days),len(set(all_days)))
        self.assertTrue(all(r["target_day"]<at.astimezone(ET).date().isoformat() for r in a))
    def test_scenario_cost_and_fail_closed(self):
        meta={"side":"CALL","strike":100,"reported_standard":True,"reported_size":100,"reported_multiplier":100}
        base=[{"return":.02}]*20;cond=[{"return":.02}]*12
        r=scenario(100,meta,{"ask":1,"bid":.95},base,cond)
        self.assertAlmostEqual(r["conditional_mean_pnl"],96.70);self.assertTrue(r["stress_mean_pnl"]>0)
        self.assertEqual(r["scenario_status"],"INVESTIGATE_UNVALIDATED");self.assertFalse(r["execution_authorized"])
        self.assertIsNone(scenario(100,dict(meta,reported_multiplier=None),{"ask":1,"bid":.95},base,cond))
        self.assertIsNone(scenario(100,meta,{"ask":1,"bid":.95},base,cond[:2]))
    def test_no_edge_not_buy(self):
        meta={"side":"PUT","strike":100,"reported_standard":True,"reported_size":100,"reported_multiplier":100}
        rows=[{"return":.02}]*20
        r=scenario(100,meta,{"ask":1,"bid":.95},rows,rows[:12])
        self.assertEqual(r["scenario_status"],"PASS_SCENARIO");self.assertLess(r["conditional_mean_pnl"],0)
    def test_quote_disappeared_invalidates(self):
        class View:
            def snapshot(self,*a):return {"rows":[]}
        at=datetime.now(UTC)
        with tempfile.TemporaryDirectory() as root:
            m=ScenarioMonitor(root,View(),calendar_functions=(bounds,lambda at:"REGULAR",lambda d:d+timedelta(days=1)))
            m.latest={"asof":at.isoformat(),"status":"UNVALIDATED_RESEARCH_SCENARIOS","rows":[{"contract_id":"US.SPY","ask":1,"bid":.95,"scenario_status":"INVESTIGATE_UNVALIDATED"}]}
            self.assertEqual(m.snapshot(at)["rows"][0]["scenario_status"],"HISTORICAL_SCENARIO")

class MetadataTests(unittest.TestCase):
    def test_fractional_snapshot_timestamp(self):
        at=datetime(2026,12,18,15,5,tzinfo=UTC)
        r=snapshot_spots([{"code":"US.SPY","suspension":False,"last_price":600,"update_time":"2026-12-18 10:04:30.301"}],["SPY"],at,lambda t:"REGULAR",ET)
        self.assertIn("SPY",r)
    def test_strict_snapshot_identity(self):
        cid="US.SPY261218C600000"
        chain=[{"code":cid,"stock_owner":"US.SPY","option_type":"CALL","strike_time":"2026-12-18","strike_price":600,"option_standard_type":"STANDARD"}]
        snapshot={"code":cid,"option_valid":True,"option_type":"CALL","strike_time":"2026-12-18","option_strike_price":600,"option_contract_size":100,"option_contract_multiplier":100,"option_implied_volatility":.2}
        a=contract_metadata(chain,[cid],[snapshot],datetime.now(UTC))[cid]
        self.assertEqual(a["reported_multiplier"],100);self.assertFalse(a["independent_contract_identity_verified"])
        b=contract_metadata(chain,[cid],[dict(snapshot,option_strike_price=601)],datetime.now(UTC))[cid]
        self.assertIsNone(b["reported_multiplier"])
    def test_rotation_bounded_to_actual_fresh_symbols(self):
        at=datetime(2026,12,18,15,5,tzinfo=UTC)
        def row(ticker,sector,change):
            return {"ticker":ticker,"sector":sector,"bar_end_at":at.isoformat(),"fresh":True,"session_class":"REGULAR","momentum_5m_pct":change,"momentum_15m_pct":change}
        s=rotating_symbols([row("QQQ","MARKET",0),row("NVDA","SEMIS",1)],("QQQ","SPY"),at)
        self.assertEqual(s[0],"SPY");self.assertIn(s[1],("QQQ","NVDA"))

if __name__=="__main__":unittest.main()
