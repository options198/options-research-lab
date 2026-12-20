import json,os,tempfile,unittest,sqlite3
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from pathlib import Path
import pandas as pd
from astronaut_research_cache import SYMBOLS,folder,write
from astronaut_ticker_ai import cycle,review_state
from astronaut_free_feed import snapshot_rows,provider_time,cycle as feed_cycle,read as feed_read
from ameiva_integrity import session_class

AT=datetime(2026,12,18,17,0,tzinfo=timezone.utc)
def cache():
    return {"rows":[dict(symbol=s,last_session="2026-12-17",captured_at=(AT-timedelta(hours=8)).isoformat(),
        raw_close=100,day_return_pct=1,returns_pct={"5":2,"20":3,"60":4,"252":5},relative_returns_pp={"20":2},
        close_vol_20_pct=30,trend="MIXED",bull=[],bear=[],analogs=[],benchmark="QQQ",limitations=[],headlines=[],
        status="COMPLETED_SESSION_CONTEXT") for s in SYMBOLS]}
def market(at):
    return {"rows":[dict(ticker=s,fresh=True,session_class="REGULAR",price=101,bar_end_at=(at-timedelta(seconds=20)).isoformat()) for s in SYMBOLS]}
def transport(path,body,timeout):
    payload=json.loads(body["messages"][1]["content"])
    text=json.dumps(dict(symbol=payload["symbol"],sources=payload["mandatory_source_ids"],interpretation="Historical trend and observed price provide context.",
        countercase="The historical trend may not persist.",invalidation="Watch for weakening relative strength.",missing_evidence="Independent verification unavailable."))
    return dict(model=body["model"],eval_count=95,done=True,done_reason="stop",message={"content":text})

@patch.dict(os.environ,{"AMEIVA_ENABLE_LOCAL_LLM":"1","AMEIVA_OLLAMA_MODEL":"qwen3:4b","AMEIVA_MOOMOO_EXISTING_RIGHTS":"1"})
class R36(unittest.TestCase):
    def test_every_symbol_receipt_and_restart(self):
        with tempfile.TemporaryDirectory() as root,patch("astronaut_ticker_ai.read",return_value=cache()):
            for i,s in enumerate(SYMBOLS):
                t=AT+timedelta(seconds=i*3)
                r=cycle(root,market(t),{},"REGULAR",t,transport,lambda:t)
                self.assertEqual(r["symbol"],s);self.assertTrue(r["market_inference"])
            v=review_state(root,t,cache())
            self.assertEqual(v["ever_reviewed"],len(SYMBOLS))
            self.assertEqual(v["latest_history_reviewed"],len(SYMBOLS))
            self.assertGreater(v["fresh_dual_reviewed"],0)
            self.assertEqual(v["reviews"]["SPY"]["receipt"]["generated_tokens"],95)
            self.assertEqual(set(v["reviews"]["SPY"]["sources"]),{"daily_SPY","bar_SPY"})
            later=review_state(root,t+timedelta(hours=1),cache())
            self.assertEqual(later["ever_reviewed"],len(SYMBOLS));self.assertEqual(later["fresh_dual_reviewed"],0)
    def test_missing_generation_or_source_fails_and_rotates(self):
        with tempfile.TemporaryDirectory() as root,patch("astronaut_ticker_ai.read",return_value=cache()):
            def fake(*a):
                r=transport(*a);r.pop("eval_count");return r
            def missing(*a):
                r=transport(*a);data=json.loads(r["message"]["content"]);data["sources"]=data["sources"][:1];r["message"]["content"]=json.dumps(data);return r
            a=cycle(root,market(AT),{},"REGULAR",AT,fake,lambda:AT)
            self.assertEqual(a["symbol"],"SPY");self.assertFalse(a["market_inference"])
            t=AT+timedelta(seconds=3);b=cycle(root,market(t),{},"REGULAR",t,missing,lambda:t)
            self.assertEqual(b["symbol"],"QQQ");self.assertFalse(b["market_inference"])
            t+=timedelta(seconds=3);c=cycle(root,market(t),{},"REGULAR",t,transport,lambda:t)
            self.assertEqual(c["symbol"],"SMH");self.assertTrue(c["market_inference"])
            self.assertEqual(review_state(root,t,cache())["ever_reviewed"],1)
    def test_exact_option_evidence_required(self):
        with tempfile.TemporaryDirectory() as root,patch("astronaut_ticker_ai.read",return_value=cache()),patch("astronaut_ticker_ai.read_snapshots",return_value={"stocks":[],"options":[dict(underlying="SPY",side="CALL",code="US.SPY261224C100000",expiry="2026-12-24",provider_at=(AT-timedelta(hours=1)).isoformat(),received_at=(AT-timedelta(hours=1)).isoformat(),fresh=False,classification="OLDER_PROVIDER_OBSERVATION",bid_price=1,ask_price=2)]}):
            with patch("astronaut_ticker_ai.historical_context",return_value=[dict(code="US.SPY261224C100000",bars=[{"session":"2026-12-17","close":1.5}])]):
                result=cycle(root,market(AT),{},"REGULAR",AT,transport,lambda:AT)
                self.assertTrue(result["market_inference"])
                r=review_state(root,AT,cache())["reviews"]["SPY"]
                self.assertEqual(set(r["sources"]),{"daily_SPY","bar_SPY","options_SPY","option_history_SPY"})
                self.assertFalse(r["sources"]["options_SPY"][0]["fresh"])
                self.assertEqual(r["current_observation_at"],market(AT)["rows"][0]["bar_end_at"])
    def test_stale_quotes_not_live(self):
        with tempfile.TemporaryDirectory() as root,patch("astronaut_ticker_ai.read",return_value=cache()):
            r=cycle(root,market(AT-timedelta(hours=1)),{},"REGULAR",AT,transport,lambda:AT)
            self.assertTrue(r["market_inference"])
            v=review_state(root,AT,cache());self.assertEqual(v["fresh_dual_reviewed"],0)
            self.assertEqual(set(v["reviews"]["SPY"]["sources"]),{"daily_SPY"})
    def test_snapshot_timestamps_and_identity(self):
        r=dict(code="US.SPY",suspension=False,update_time="2026-12-18 11:59:50",last_price=100)
        self.assertEqual(snapshot_rows([r],["US.SPY"],AT)["US.SPY"]["provider_at"],"2026-12-18T16:59:50+00:00")
        self.assertFalse(snapshot_rows([r,r],["US.SPY"],AT))
        self.assertFalse(snapshot_rows([dict(r,update_time="2026-12-18 12:00:01")],["US.SPY"],AT))
        with self.assertRaises(ValueError):provider_time("2026-11-01 01:30:00")
        code="US.SPY270115C100000";m=dict(stock_owner="US.SPY",option_type="CALL",strike_time="2027-01-15",strike_price=100)
        opt=dict(r,code=code,stock_owner="US.SPY",option_type="CALL",strike_time="2027-01-15",option_valid=True,option_strike_price=100,bid_price=2,ask_price=1)
        o=snapshot_rows([opt],[code],AT,{code:m})[code]
        self.assertIsNone(o["bid_price"]);self.assertFalse(o["exchange_verified"])
        self.assertFalse(snapshot_rows([dict(opt,stock_owner="US.QQQ")],[code],AT,{code:m}))
    def test_free_feed_archive_and_quota(self):
        class Q:
            history_calls=0
            def get_market_snapshot(self,codes):
                return 0,pd.DataFrame([dict(code=c,suspension=False,update_time="2026-12-18 11:59:50",last_price=100,
                   stock_owner="US.SPY",option_type="CALL" if "C100" in c else "PUT",strike_time="2026-12-24",
                   option_valid=True,option_strike_price=100,bid_price=1,ask_price=2) for c in codes])
            def get_option_chain(self,c,start,end):
                return 0,pd.DataFrame([dict(code="US.SPY261224"+k+"100000",stock_owner=c,strike_time="2026-12-24",option_type=side,strike_price=100,suspension=False) for k,side in (("C","CALL"),("P","PUT"))])
            def request_history_kline(self,code,**kw):
                Q.history_calls+=1
                return 0,pd.DataFrame([dict(code=code,time_key="2026-12-17",open=1,high=2,low=.8,close=1.5,volume=10)]),None
            def close(self):pass
        with tempfile.TemporaryDirectory() as root:
            r=feed_cycle(root,Q,lambda:AT)
            self.assertEqual(r["stock_recent"],len(SYMBOLS));self.assertEqual(r["option_recent"],2)
            self.assertEqual(r["archived_snapshots"],2);self.assertEqual(r["historical_bars"],1)
            self.assertEqual(Q.history_calls,1)
            feed_cycle(root,Q,lambda:AT+timedelta(seconds=20))
            self.assertEqual(Q.history_calls,1)
            self.assertEqual(feed_read(root,AT+timedelta(minutes=5))["stock_recent"],0)
            self.assertFalse(feed_read(root,AT)["execution_authorized"])

if __name__=="__main__":unittest.main()
