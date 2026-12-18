import unittest
from datetime import date,datetime,timedelta,timezone
from unittest.mock import patch
from zoneinfo import ZoneInfo
import pandas as pd
from ameiva_ticker_r24 import normalize, evidence, validate, TickerService, compact_research, packet_summary

UTC=timezone.utc
ET=ZoneInfo("America/New_York")
def bounds(d):
    if d.weekday()>=5:return None
    return datetime(d.year,d.month,d.day,9,30,tzinfo=ET),datetime(d.year,d.month,d.day,16,tzinfo=ET)
def frame(times,closes):
    return pd.DataFrame({"Open":closes,"High":[c+1 for c in closes],"Low":[c-1 for c in closes],"Close":closes,"Volume":[100]*len(closes)},index=pd.DatetimeIndex(times))

class TickerResearchTests(unittest.TestCase):
    def test_regular_completed_only(self):
        d=date(2026,12,17);opened,closed=bounds(d)
        df=frame([opened-timedelta(minutes=5),opened,opened+timedelta(minutes=5),closed],[100,101,102,103])
        bars=normalize(df,"1D",opened+timedelta(minutes=7),bounds)
        self.assertEqual([b["close"] for b in bars],[101])
        self.assertEqual(datetime.fromisoformat(bars[0]["end_at"]),opened+timedelta(minutes=5))
    def test_duplicate_conflict_invalid_hlc(self):
        opened,_=bounds(date(2026,12,17))
        df=frame([opened,opened,opened+timedelta(minutes=5)],[100,101,102])
        df.iloc[2,df.columns.get_loc("Low")]=0
        self.assertEqual(normalize(df,"1D",opened+timedelta(minutes=30),bounds),[])
    def test_daily_no_lookahead(self):
        d=date(2026,12,17);opened,closed=bounds(d)
        before=opened-timedelta(days=1)
        df=frame([before.replace(hour=0,minute=0),opened.replace(hour=0,minute=0)],[100,110])
        bars=normalize(df,"1Y",closed-timedelta(minutes=1),bounds)
        self.assertEqual(len(bars),1)
        self.assertEqual(bars[0]["session"],"2026-12-16")
    def test_analogs_and_matched_relative(self):
        start=date(2025,1,1)
        bars=[dict(session=(start+timedelta(days=i)).isoformat(),close=100+i,high=101+i,low=99+i,volume=100) for i in range(200)]
        result=evidence(bars,bars)
        self.assertEqual(result["relative_20_pp"],0)
        self.assertEqual(result["atr_14"],2)
        self.assertGreaterEqual(result["analogs"][1]["count"],20)
        self.assertEqual(result["status"],"DESCRIPTIVE_ONLY")
        self.assertNotIn("probability",result)
    def test_cache_and_exact_ticker(self):
        opened,_=bounds(date(2026,12,17))
        def provider(symbol,period,interval):
            return frame([opened],[100])
        service=TickerService(provider)
        with patch("ameiva_ticker_r24.normalize",side_effect=lambda df,f,t:normalize(df,f,t,bounds)) as norm:
            result=service.research("NEW","1D",opened+timedelta(minutes=10))
            again=service.research("NEW","1D",opened+timedelta(minutes=11))
            self.assertEqual(norm.call_count,3)
        self.assertEqual(result["symbol"],"NEW")
        self.assertEqual(again["chart"]["bars"][0]["close"],100)
        self.assertEqual(compact_research(result)["symbol"],"NEW")
        self.assertFalse(result["execution_authorized"])
    def test_cache_snapshot_isolation(self):
        opened,_=bounds(date(2026,12,17))
        service=TickerService(lambda *args: frame([opened],[100]))
        at=opened+timedelta(minutes=10)
        with patch("ameiva_ticker_r24.normalize",side_effect=lambda df,f,t:normalize(df,f,t,bounds)) as norm:
            first=service.chart("SPY","1D",at)
            first["bars"][0]["close"]=999
            second=service.chart("SPY","1D",at)
            self.assertEqual(second["bars"][0]["close"],100)
            second["bars"].clear()
            self.assertEqual(service.chart("SPY","1D",at)["bars"][0]["close"],100)
            self.assertEqual(norm.call_count,1)

    def test_naive_timestamp_rejected(self):
        service=TickerService(lambda *args: self.fail("provider must not run"))
        at=datetime(2026,12,17,12)
        with self.assertRaises(ValueError):
            service.chart("SPY","1D",at)
        with self.assertRaises(ValueError):
            service.research("SPY","1D",at)

    def test_invalid_input(self):
        for symbol in ["../../etc","SPY;","", "aapl"]:
            with self.assertRaises(ValueError):validate(symbol,"1D")
        with self.assertRaises(ValueError):validate("SPY","BAD")
    def test_no_provider_no_synthetic(self):
        service=TickerService(lambda *args: (_ for _ in ()).throw(RuntimeError("fail")))
        result=service.research("SPY","1D",datetime.now(UTC))
        self.assertEqual(result["chart"]["bars"],[])
        self.assertEqual(result["decision"],"PASS")
    def test_packet_is_not_an_alert(self):
        p=packet_summary({"cached":True,"result":{"symbol":"SPY","data_kind":"SYNTHETIC","horizons":{"60":{"contracts":[{"contract_id":"X","passes_cross_model_review":True}]}}}},datetime.now(UTC))
        self.assertTrue(p["cached"])
        self.assertEqual(p["data_kind"],"SYNTHETIC")
        self.assertFalse(p["execution_authorized"])
        self.assertEqual(p["decision"],"PASS")

if __name__=="__main__":unittest.main()
