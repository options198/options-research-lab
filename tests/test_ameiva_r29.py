"""Regression cases. No network, quotes or credentials required."""
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from ameiva_live_capture_r27 import contract_metadata
from ameiva_managed_scanner import collect, FIELDS
from ameiva_news_relevance_r17 import mentions
from ameiva_pulse_r29 import Focus, direction, screen, chart_read
from ameiva_scenario_r28 import scenario
from noesis_workspace import local_market


AT = datetime(2026,12,18,17,50,20,tzinfo=timezone.utc)
END = AT.replace(second=0)
CLOSE = END.replace(hour=21,minute=0).isoformat()
CID = "US.CRWV261218C54000"


def scan(symbol,price,end=END):
    return dict(Ticker=symbol, Sector="TECH", Price=price, Bar_Time_CT=(end-timedelta(minutes=1)).isoformat(),
                **{"Change_%":1,"5m_%":.3,"15m_%":.5,"VWAP_Est":54})


def stock(symbol="CRWV", price=54.48):
    return dict(ticker=symbol,sector="AI_INFRA",price=price,momentum_5m_pct=.4,momentum_15m_pct=.8,
                session_class="REGULAR",bar_end_at=END.isoformat(),vwap_est=54,session_close_at=CLOSE,
                fresh=True,change=2)


def metadata(**extra):
    chain=dict(code=CID,stock_owner="US.CRWV",suspension=False,strike_price=54,strike_time="2026-12-18",
               option_type="CALL",option_standard_type="STANDARD")
    snap=dict(code=CID,stock_owner="US.CRWV",option_valid=True,option_type="CALL",option_strike_price=54,
              strike_time="2026-12-18",option_contract_size=100,option_contract_multiplier="N/A")
    return contract_metadata([chain],[CID],[dict(snap,**extra)],AT)[CID]


class Scanner(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def write(self,name,*rows):
        with (self.root/name).open("w",newline="") as fp:
            w=csv.DictWriter(fp,fieldnames=FIELDS)
            w.writeheader()
            w.writerows(rows)

    def test_partial_feed_and_prior_after_hours(self):
        self.write("ameiva_latest_scan.csv",scan("CRWV",49.94,END-timedelta(hours=19)),scan("MU",110))
        self.write("ameiva_managed_scan.csv",scan("CRWV",54.48))
        self.write("noesis_latest_scan.csv",scan("SPY",790,END+timedelta(minutes=1)))
        result=local_market(self.root,AT)
        self.assertEqual({r["ticker"]:r["price"] for r in result["rows"]},{"CRWV":54.48,"MU":110})
        self.assertEqual(result["fresh_regular_count"],2)
        self.assertEqual(result["diagnostics"]["future"],1)
        self.assertEqual(local_market(self.root,AT+timedelta(minutes=5))["fresh_regular_count"],0)

    def test_same_minute_disagreement(self):
        self.write("ameiva_latest_scan.csv",scan("CRWV",49.94))
        self.write("ameiva_managed_scan.csv",scan("CRWV",54.48))
        result=local_market(self.root,AT)
        self.assertEqual(result["fresh_regular_count"],0)
        self.assertIsNone(result["rows"][0]["price"])
        self.assertEqual(result["diagnostics"]["price_conflict"],1)

    def test_partial_without_previous_and_no_feature_fabrication(self):
        ix=pd.date_range("2026-12-18 14:30",END.replace(tzinfo=None),freq="min",tz="UTC")
        df=pd.DataFrame(dict(Open=104.,Close=104.,High=105.,Low=103.,Volume=30.),index=ix)
        result=collect(self.root,provider=lambda s:{"CRWV":df},now=lambda:AT)
        self.assertEqual(result["missing_prior_close"],1)
        r=local_market(self.root,AT)["rows"][0]
        self.assertIsNone(r["change"])
        self.assertIsNone(r["gap_pct"])
        self.assertEqual(r["vwap_est"],104.)
        self.assertEqual(r["bar_end_at"],END.isoformat())
        collect(self.root,provider=lambda s:{"CRWV":df.drop(ix[-3])},now=lambda:AT)
        r=local_market(self.root,AT)["rows"][0]
        self.assertIsNone(r["vwap_est"])
        self.assertIsNone(r["momentum_5m_pct"])

    def test_direction_and_missing_benchmark(self):
        a=stock()
        ref={"QQQ":dict(stock("QQQ"),momentum_15m_pct=.1)}
        self.assertEqual(direction(a,ref,AT)["bias"],"BULLISH")
        self.assertEqual(direction(dict(a,momentum_5m_pct=-1),ref,AT)["bias"],"MIXED")
        self.assertEqual(direction(dict(a,price=51,momentum_5m_pct=-1,momentum_15m_pct=-1),ref,AT)["bias"],"BEARISH")
        ref["QQQ"]["bar_end_at"]=(END-timedelta(minutes=1)).isoformat()
        self.assertEqual(direction(a,ref,AT)["bias"],"WAIT")
        self.assertEqual(direction(a,{},AT)["bias"],"WAIT")
        self.assertEqual(direction(a,ref,END+timedelta(seconds=121))["bias"],"WAIT")

    def test_chart_fallback_is_descriptive_and_requires_full_prefix(self):
        def fetch(s,*_):
            t=END.replace(hour=14,minute=30)
            bars=[]
            for i in range(40):
                p=100+(i if s=="CRWV" else 0)
                bars.append(dict(at=t.isoformat(),end_at=(t+timedelta(minutes=5)).isoformat(),
                                 open=p,high=p+1,low=p-1,close=p,volume=50))
                t+=timedelta(minutes=5)
            return dict(symbol=s,frame="1D",bars=bars)
        f=fetch("CRWV")
        r=chart_read("CRWV",f,fetch,AT)
        self.assertEqual(r["bias"],"BULLISH")
        self.assertFalse(r["execution_authorized"])
        self.assertIsNone(chart_read("CRWV",f,fetch,AT+timedelta(minutes=5)))
        f["bars"].pop(3)
        self.assertIsNone(chart_read("CRWV",f,fetch,AT))

    def test_focus_expires(self):
        f=Focus()
        market=local_market(self.root,AT)
        f.set("CRWV",AT,market)
        self.assertEqual(f.get(AT)["symbol"],"CRWV")
        self.assertEqual(f.get(AT+timedelta(minutes=20)),{})
        with self.assertRaises(ValueError):f.set("../../",AT,market)

    def test_mu_title(self):
        self.assertTrue(mentions("MU Q1 Earnings: Buybacks and Apple deal","MU"))
        self.assertFalse(mentions("Why mu is used as a unit","MU"))


class Contracts(TestCase):
    def test_proxy_does_not_fill_reported_multiplier(self):
        meta=metadata()
        self.assertIsNone(meta["reported_multiplier"])
        self.assertEqual(meta["size_basis"],"STANDARD_100_SHARE_PROXY")
        self.assertFalse(meta["independent_contract_identity_verified"])
        for args in ({"option_contract_multiplier":10},{"option_contract_size":99},{"stock_owner":"US.MU"},
                     {"option_type":"PUT"},{"index_option_type":"NORMAL"},{"strike_time":"2026-12-21"},
                     {"option_contract_multiplier":"bad"},{"option_strike_price":55}):
            self.assertIsNone(metadata(**args)["scenario_multiplier"])

    def test_cost_levels_and_freshness(self):
        meta=metadata()
        q=dict(code=CID,underlying="CRWV",bid=1.0,ask=1.05,received_at=AT.isoformat(),recent_receipt=True)
        books=dict(rows=[q],active=True,discovery={"contracts":{CID:meta}})
        ref=[{"return":.05}]*20
        c=scenario(54.48,meta,q,ref,ref[:12])
        c.update(contract_id=CID,underlying="CRWV",side="CALL",expiry=meta["expiry"],strike=54,
                 spot=54.48,spot_bar_end_at=END.isoformat(),still_matches_book=True,
                 bid=1.,ask=1.05,decision_at=AT.isoformat())
        rows={"CRWV":dict(stock(),read=dict(bias="BULLISH"))}
        def run(t=AT):
            return screen(books,dict(rows=[c]),rows,t)[0]
        item=run()
        self.assertEqual(item["cost"],108.30)
        self.assertAlmostEqual(item["breakeven"],55.083)
        self.assertAlmostEqual(item["double_at"],56.166)
        self.assertTrue(item["review"])
        self.assertFalse(item["execution_authorized"])
        self.assertFalse(run(AT+timedelta(seconds=11))["review"])
        q["ask"]=1.06
        self.assertFalse(run()["review"])
        q["ask"]=1.05
        rows["CRWV"]["read"]["bias"]="BEARISH"
        self.assertFalse(run()["review"])
        rows["CRWV"]["read"]["bias"]="BULLISH"
        c["spot"]=54.47
        self.assertFalse(run()["review"])
        c["spot"]=54.48
        c["capture_id"]=9
        self.assertFalse(run()["review"])

    def test_put_direction_and_spread(self):
        q=dict(code="US.CRWV261218P54000",underlying="CRWV",bid=1.,ask=1.05,received_at=AT.isoformat(),recent_receipt=True)
        meta=dict(metadata(),side="PUT")
        b=dict(rows=[q],active=True,discovery={"contracts":{q["code"]:meta}})
        self.assertAlmostEqual(screen(b,{}, {},AT)[0]["double_at"],51.834)
        q["bid"]=.5
        self.assertNotIn("cost",screen(b,{}, {},AT)[0])

    def test_neighboring_strikes_are_compared_only_at_similar_times(self):
        from ameiva_pulse_r29 import compare_strikes
        a=dict(underlying="CRWV",side="CALL",strike=54,bid=2.51,ask=2.52,cost=255,
               received_at=AT.isoformat(),expiry="2026-12-18",review=True)
        b=dict(a,strike=55,bid=1.,ask=1.1)
        out=compare_strikes([dict(a),dict(b)])
        self.assertTrue(all(not r["review"] and r["spread_check"]=="Conflict" for r in out))
        out=compare_strikes([dict(a),dict(b,received_at=(AT-timedelta(seconds=4)).isoformat())])
        self.assertTrue(all(r["neighbor_count"]==0 for r in out))
        out=compare_strikes([dict(a),dict(b,bid=2.,ask=2.1)])
        self.assertTrue(all(r["review"] and r["neighbor_count"]==1 for r in out))

    def test_invalid_expired_and_opposite_reads_do_not_promote(self):
        from ameiva_pulse_r29 import build_pulse
        from ameiva_moomoo_research_r26 import ResearchBooks
        from ameiva_scenario_r28 import ScenarioMonitor
        with TemporaryDirectory() as d:
            view=ResearchBooks()
            r=build_pulse(local_market(d,AT),AT,view,ScenarioMonitor(d,view),{}, {})
            self.assertEqual(r["options"],[])
            self.assertEqual(r["decision"],"PASS")
            self.assertFalse(r["execution_authorized"])
