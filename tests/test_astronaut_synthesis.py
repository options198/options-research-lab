import json
import unittest
from datetime import datetime,timedelta
from unittest.mock import patch
from ameiva_assistant import research
from ameiva_ollama_r26 import ask
from astronaut_synthesis import pattern,costs

AT="2026-12-16T14:55:00Z"


def bars():
    end=datetime.fromisoformat(AT)
    return [dict(start_at=(end-timedelta(minutes=i*5+5)).isoformat(),
                 end_at=(end-timedelta(minutes=i*5)).isoformat(),
                 open=100,high=101,low=99 if i else 98,close=100,volume=100)
            for i in reversed(range(5))]


class Synthesis(unittest.TestCase):
    def test_sweep(self):
        b=bars()
        self.assertEqual(pattern(b,AT)["state"],"LOW_SWEEP_RECLAIM")
        b[-1]["high"]=102
        self.assertEqual(pattern(b,AT)["state"],"BOTH_EDGES_SEQUENCE_UNKNOWN")
        b[-1]["low"]=99
        self.assertEqual(pattern(b,AT)["state"],"HIGH_SWEEP_REJECTION")

    def test_stale(self):
        self.assertEqual(pattern(bars(),"2026-12-16T15:00:00Z")["state"],"WAIT_COMPLETE_BARS")
        self.assertEqual(pattern(bars()[1:],AT)["state"],"WAIT_COMPLETE_BARS")

    def test_spread(self):
        q=dict(ticker="MU",contract_id="fixture",quote_at=AT,bid=1.8,ask=2,
               quote_integrity=dict(metadata_valid=True))
        s=dict(asof=AT,contracts=dict(report_recent=True,rows=[q]))
        self.assertAlmostEqual(costs(s,"MU")[0]["spread_loss_pct"],10)
        q["bid"]=3
        self.assertFalse(costs(s,"MU"))
        q.update(bid=1,quote_at="2026-12-16T14:54:54Z")
        self.assertFalse(costs(s,"MU"))

    def test_duplicate_isolation(self):
        q=dict(ticker="MU",contract_id="dup",quote_at=AT,bid=1,ask=2,
               quote_integrity=dict(metadata_valid=True))
        s=dict(asof=AT,contracts=dict(report_recent=True,rows=[q,q,dict(q,contract_id="good")]))
        self.assertEqual([r["contract"] for r in costs(s,"MU")],["good"])

    def test_invalid_cache(self):
        from astronaut_horizons import consistent
        self.assertFalse(consistent({}))
        self.assertFalse(consistent(dict(weekly_close=10,daily_close=10,ema13=8,sma20=7,
            upper=11,lower=8,weekly_state="BELOW_BOTH",daily_state="INSIDE")))

    def test_model_payload(self):
        state=dict(asof=AT,tape=dict(charts={"MU":{"bars":bars()}}))
        local=research("MU",state)
        payloads=[]
        def transport(path,data,timeout):
            payloads.append(json.loads(data["messages"][-1]["content"]))
            obj={"topics":["chart"]} if len(payloads)==1 else {}
            return dict(done=True,message=dict(content=json.dumps(obj)))
        with patch("ameiva_ollama_r26.status",return_value={"status":"MODEL_INSTALLED_UNTESTED"}):
            result=ask("MU",state,local,lambda *a:{},transport)
        self.assertIn("LOW_SWEEP_RECLAIM",payloads[-1]["canonical_summary"])
        self.assertEqual(result["decision"],"PASS")
