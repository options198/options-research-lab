import json,tempfile,unittest,sqlite3
from datetime import datetime,timezone,timedelta,date
from zoneinfo import ZoneInfo
from unittest.mock import patch
from pathlib import Path
import pandas as pd
from ameiva_global_news_r25 import cycle as news_cycle,read as news_read,parse,pubdate
from ameiva_overnight_r25 import clean,phase,next_open,OvernightService
from ameiva_session_prep_r25 import row,cycle as prep_cycle,read as prep_read,last_completed_session
from ameiva_global_tape_r25 import analyze
from ameiva_quote_bridge_r25 import fingerprint,match,run,SOURCE
from ameiva_ticker_r24 import TickerService
from ameiva_stream_status import read as stream_read
UTC=timezone.utc;ET=ZoneInfo("America/New_York")

def d(h,m=0,day=18):return datetime(2026,12,day,h,m,tzinfo=ET)
def bar(t,code="US.SPY",close=100):
    return dict(code=code,time_key=t.strftime("%Y-%m-%d %H:%M:%S"),open=close,high=close+1,low=close-1,close=close,volume=100)

class SessionTests(unittest.TestCase):
    def test_session_phases(self):
        self.assertEqual(phase(d(23,day=17)),"OVERNIGHT")
        self.assertEqual(phase(d(3)),"OVERNIGHT")
        self.assertEqual(phase(d(5)),"PREMARKET")
        self.assertEqual(phase(d(10)),"REGULAR")
        self.assertEqual(phase(d(17)),"AFTER_HOURS")
        self.assertEqual(phase(d(21)),"UNCLASSIFIED") # Friday evening
        self.assertEqual(next_open(d(3)),d(9,30))
        self.assertEqual(last_completed_session(d(3)),"2026-12-17")
    def test_overnight_identity_and_future_rejection(self):
        at=d(3,12)
        rows=[bar(d(23,day=17)),bar(d(3)),bar(d(3,10)),bar(d(3,5),code="US.QQQ"),bar(d(2),close=0)]
        x=clean(rows,"SPY",at,"MOOMOO_ALL")
        self.assertEqual(len(x),2)
        self.assertTrue(all(b["phase"]=="OVERNIGHT" for b in x))
        self.assertEqual(len(clean(rows,"SPY",at,"YAHOO_ETH")),0)
    def test_duplicate_conflict(self):
        self.assertEqual(clean([bar(d(2)),bar(d(2),close=102)],"SPY",d(3),"MOOMOO_ALL"),[])
    def test_provider_fallback_never_claims_overnight(self):
        s=OvernightService(moomoo=lambda *_: (_ for _ in ()).throw(RuntimeError()),yahoo=lambda *_:[bar(d(17,day=17)),bar(d(2))],
                           env={"AMEIVA_MOOMOO_EXISTING_RIGHTS":"1"})
        x=s.chart("SPY",d(3))
        self.assertEqual(x["status"],"EXTENDED_HOURS_ONLY")
        self.assertEqual(x["overnight_bars"],0)
        self.assertFalse(x["exchange_realtime_verified"])
    def test_provider_24h_requests_only_existing_rights(self):
        called=[]
        s=OvernightService(moomoo=lambda *_:called.append(1) or [bar(d(2))],yahoo=lambda *_:[],env={})
        self.assertEqual(s.chart("SPY",d(3))["bars"],[])
        self.assertEqual(called,[])
        s=OvernightService(moomoo=lambda *_:called.append(1) or [bar(d(2))],yahoo=lambda *_:[],env={"AMEIVA_MOOMOO_EXISTING_RIGHTS":"1"})
        self.assertEqual(s.chart("SPY",d(3))["overnight_bars"],1)
        self.assertEqual(called,[1])
    def test_reference_close_identity_and_coverage(self):
        chart={"bars":clean([bar(d(2),close=102)],"SPY",d(3),"MOOMOO_ALL"),"status":"MOOMOO_ALL_REPORTED","overnight_bars":1}
        daily={"bars":[{"session":"2026-12-17","end_at":d(16,day=17).isoformat(),"close":100}]}
        r=row("SPY",chart,daily,d(3),"2026-12-17")
        self.assertAlmostEqual(r["since_close_pct"],2)
        self.assertFalse(r["recent_observation"])
        self.assertIsNone(row("SPY",chart,daily,d(3),"2026-12-16")["since_close_pct"])
    def test_on_demand_24h_route_and_background_brief(self):
        at=d(3);extended=OvernightService(moomoo=lambda symbol,_:[bar(d(2),code="US."+symbol,close=102)],yahoo=lambda *_:[],env={"AMEIVA_MOOMOO_EXISTING_RIGHTS":"1"})
        service=TickerService(history=lambda *_:pd.DataFrame(),extended=extended)
        result=service.research("SPY","24H",at)
        self.assertEqual(result["chart"]["overnight_bars"],1)
        self.assertEqual(result["session_context"]["bar_phase"],"OVERNIGHT")
        self.assertFalse(result["execution_authorized"])
        with tempfile.TemporaryDirectory() as root:
            prep_cycle(root,service,at,symbols=("SPY",))
            brief=prep_read(root,at)
            self.assertEqual(brief["rows"][0]["symbol"],"SPY")
            self.assertEqual(brief["status"],"DESCRIPTIVE_BRIEF")
            self.assertEqual(prep_read(root,at+timedelta(minutes=16))["status"],"STALE_BRIEF")
    def test_global_tape_requires_matched_time(self):
        at=d(3,10);df=pd.DataFrame({"Close":[100,103]},index=pd.DatetimeIndex([d(2),d(3)]))
        x=analyze(df,at)
        self.assertAlmostEqual(x["one_hour_pct"],3)
        self.assertIsNone(x["twenty_four_hour_pct"])

class NewsTests(unittest.TestCase):
    def test_feed_chronology_and_unsafe_xml(self):
        at=d(3);raw=b"<rss><channel><item><title>Oil rises</title><link>https://example.org/one</link><pubDate>Fri, 18 Dec 2026 07:05:00 GMT</pubDate></item><item><title>Future news</title><link>https://example.org/two</link><pubDate>2026-12-19T10:00:00Z</pubDate></item><item><title>Bad</title><link>javascript:alert(1)</link></item></channel></rss>"
        v=parse(raw,"Fixture",at)
        self.assertEqual(len(v),2);self.assertEqual(v[0]["category"],"ENERGY");self.assertEqual(v[1]["publication_status"],"FUTURE_TIMESTAMP")
        with self.assertRaises(ValueError):parse(b"<!DOCTYPE rss><rss/>","Fixture",at)
        self.assertIsNone(pubdate("2026-12-18",at)[0])
    def test_dedup_and_failed_feed_retains_news(self):
        at=d(3).astimezone(UTC);raw=b"<rss><channel><item><title>World trade</title><link>https://example.org/news</link></item></channel></rss>"
        with tempfile.TemporaryDirectory() as root:
            news_cycle(root,fetcher=lambda _:raw,clock=lambda:at,feeds={"Fixture":"https://example.org/rss"})
            news_cycle(root,fetcher=lambda _:raw,clock=lambda:at+timedelta(minutes=3),feeds={"Fixture":"https://example.org/rss"})
            x=news_read(root,at+timedelta(minutes=3));self.assertEqual(len(x["rows"]),1);self.assertEqual(x["rows"][0]["first_seen_at"],at.isoformat())
            def fail(_):raise OSError("offline")
            news_cycle(root,fetcher=fail,clock=lambda:at+timedelta(minutes=6),feeds={"Fixture":"https://example.org/rss"})
            x=news_read(root,at+timedelta(minutes=6));self.assertEqual(len(x["rows"]),1);self.assertFalse(x["feeds"][0]["fresh"])

class BridgeTests(unittest.TestCase):
    def sample(self):
        now=d(10).astimezone(UTC);t=now-timedelta(seconds=2);received=now-timedelta(seconds=1)
        cid="SPY261221C00600000";quotes={"T":"q","S":cid,"t":t.isoformat(),"bp":2.0,"ap":2.1,"bs":5,"as":6}
        fp=fingerprint("opra",cid,received,t,quotes)
        stream={"quotes":[{"contract_id":cid,"feed":"opra","status":"RECENT_REPORTED_OPRA_UNVERIFIED","recent":True,
                           "bid":2.0,"ask":2.1,"bid_size":5,"ask_size":6,"exchange_at":t.isoformat(),"received_at":received.isoformat(),"fingerprint":fp}]}
        contract={"id":cid,"symbol":"SPY","side":"C","strike":600,"expires_at":"2026-12-21T21:00:00+00:00",
            "published_at":t.isoformat(),"quote_at":t.isoformat(),"captured_at":received.isoformat(),"source_id":SOURCE,"fingerprint":fp,
            "bid":2.0,"ask":2.1,"bid_size":5,"ask_size":6,"multiplier":100,"quote_verified":True,"rights_cleared":True,
            "standard_deliverable":True,"exercise_style":"american","discrete_dividend_risk":False,"iv_valid":True,"iv":.2}
        bundle={"data_kind":"PROSPECTIVE_RESEARCH","query":{"decision_at":now.isoformat(),"issuer":"SPY"},"market":{"symbol":"SPY"},"history":[{}],"contracts":[contract]}
        return now,bundle,stream
    def test_exact_match_and_model_invocation(self):
        at,b,s=self.sample();audit,accepted=match(b,s,at)
        self.assertEqual(audit["matched"],1);self.assertEqual(accepted,b["contracts"])
        calls=[]
        def rank(hist,q,market,contracts,h,**kw):
            calls.append((h,contracts));return {"status":"RESEARCH_ONLY","ranked":[{"id":contracts[0]["id"],"empirical_ev":1,"joint_stress_ev":-1}]}
        result=run(b,s,at,ranker=rank)
        self.assertEqual([c[0] for c in calls],[60,390,780])
        self.assertEqual(result["status"],"MODELED_RESEARCH_ONLY");self.assertFalse(result["execution_authorized"])
    def test_reject_altered_quote_or_attestation(self):
        at,b,s=self.sample();b["contracts"][0]["ask"]=2.11
        self.assertEqual(match(b,s,at)[0]["matched"],0)
        at,b,s=self.sample();b["contracts"][0]["quote_verified"]=False
        self.assertEqual(match(b,s,at)[0]["matched"],0)
        at,b,s=self.sample();b["contracts"][0]["fingerprint"]="different"
        self.assertEqual(match(b,s,at)[0]["matched"],0)
    def test_reject_indicative_stale_and_overnight(self):
        at,b,s=self.sample();s["quotes"][0]["feed"]="indicative"
        self.assertEqual(match(b,s,at)[0]["matched"],0)
        at,b,s=self.sample();self.assertEqual(match(b,s,at+timedelta(seconds=6))[0]["status"],"STALE_OR_FUTURE_DECISION")
        self.assertEqual(match(b,s,d(3))[0]["status"],"OUTSIDE_REGULAR_SESSION")
    def test_asof_ledger_not_newer_than_decision(self):
        at,b,s=self.sample();q=s["quotes"][0];cid=q["contract_id"]
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"noesis_stream.sqlite3"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE health(seq INTEGER,feed TEXT,at TEXT,state TEXT)")
                db.execute("CREATE TABLE events(seq INTEGER,feed TEXT,symbol TEXT,received TEXT,exchange_at TEXT,payload TEXT,kind TEXT)")
                db.execute("INSERT INTO health VALUES(1,'opra',?,'subscribed')",((at-timedelta(seconds=10)).isoformat(),))
                for i,t in enumerate((at-timedelta(seconds=2),at+timedelta(seconds=1)),1):
                    raw={"T":"q","S":cid,"t":t.isoformat(),"bp":2.0,"ap":2.1,"bs":5,"as":6}
                    db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?)",(i,"opra",cid,(t+timedelta(seconds=1)).isoformat(),t.isoformat(),json.dumps(raw),"q"))
            with patch.dict("os.environ",{"NOESIS_LEDGER":str(path)}):
                r=stream_read(root,at,asof_cutoff=True)
            self.assertEqual(len(r["quotes"]),1);self.assertEqual(r["quotes"][0]["exchange_at"],q["exchange_at"])
            self.assertEqual(r["quotes"][0]["fingerprint"],q["fingerprint"])

if __name__=="__main__":unittest.main()
