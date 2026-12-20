"""Synthetic only. The offline transport cannot verify a local model installation."""
import json
import os
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import patch

import astronaut_benbsp as ben
import astronaut_quant_r38 as quant
import astronaut_ticker_ai as ai
import test_astronaut_r45 as shadow
from astronaut_research_cache import SYMBOLS,folder,load,write
from test_astronaut_r36 import cache,transport
from test_astronaut_r38 import fixtures,AT


def candles():
    return [dict(open=100,close=100,low=99,high=101,volume=100) for _ in range(61)]


def response(path,body,timeout):
    raw=transport(path,body,timeout)
    msg=json.loads(raw["message"]["content"])
    data=json.loads(body["messages"][1]["content"])["observations"]
    case=data["quant_"+msg["symbol"]]["benbsp"]
    assert case["symbol"]==msg["symbol"]
    assert "structure_assessment" in body["format"]["required"]
    msg.update(model_assessment="A synthetic volatility comparison.",structure_assessment="Synthetic challenge to "+case["setup"])
    raw["message"]["content"]=json.dumps(msg)
    return raw


class Structure(unittest.TestCase):
    def test_prior_levels_and_ambiguous(self):
        rows=candles()
        rows[-1].update(high=105,close=100.5)
        case=ben._setup(rows)
        self.assertEqual(case["channel20"]["resistance"],101)
        self.assertEqual(case["setup"],"FAILED_BREAKOUT")
        self.assertEqual(ben.outcome(case,[dict(high=106,low=99)]),("AMBIGUOUS",1))
        self.assertEqual(ben.outcome(case,[dict(high=104,low=99)]),("TARGET",1))
        self.assertEqual(ben.outcome(case,[dict(high=106,low=100.4)]),("INVALIDATED",1))
        rows[-1].update(low=98)
        self.assertEqual(ben._setup(rows)["direction"],0)

    def test_both_sides_and_missing_data(self):
        rows=candles()
        data=dict(symbol="MU",bars=rows,days=["2026-12-18"],fingerprint="test")
        for high,low,close,setup in [(103,99,102,"BREAKOUT"),(101,97,98,"BREAKDOWN"),
                                     (101,98,99.5,"FAILED_BREAKDOWN"),(101,99,100,"NO_SETUP")]:
            rows[-1].update(high=high,low=low,close=close)
            result=ben.analyze(data,{})
            self.assertEqual(result["setup"],setup)
            self.assertIsNone(result["benchmark_confirms"])
            self.assertFalse(result["execution_authorized"])
        rows[-1]["volume"]=float("nan")
        self.assertEqual(ben.analyze(data,{})["status"],"UNSUPPORTED_OHLCV")
        self.assertEqual(ben.analyze(dict(data,bars=rows[:60]),{})["status"],"WARMUP")

    def test_future_path_is_never_part_of_query(self):
        rows=candles()
        rows[-1].update(high=104,close=102)
        rows+=candles()[:5]
        rows.append(dict(rows[60],high=108,close=106))
        data=dict(symbol="MU",bars=rows,days=["2026-12-18"],fingerprint="test")
        case=ben.analyze(data,{})
        self.assertEqual(case["matched_paths"],1)
        self.assertEqual(case["outcomes"],{"INVALIDATED":1})
        self.assertIsNone(case["median_sessions_to_target"])

    def test_prospective_dedup_no_early_settlement(self):
        with tempfile.TemporaryDirectory() as root:
            for n,end,hour in [(320,"2026-12-18",AT),(325,"2026-12-28",datetime(2026,12,29,1,tzinfo=timezone.utc))]:
                row=fixtures(root,"NVDA",hour,end,n)
                model=quant.compute(root,row,hour)
                quant.track(root,model,hour)
                quant.track(root,model,hour)
            old=quant.ledger(root,AT)["benbsp"]
            latest=quant.ledger(root,hour)["benbsp"]
            self.assertEqual(old["frozen"],1)
            self.assertFalse(old["outcomes"])
            self.assertEqual(latest["frozen"],2)
            self.assertEqual(sum(latest["outcomes"].values()),1)
            self.assertNotIn("REVISED_BASIS",latest["outcomes"])

    @patch.dict(os.environ,{"AMEIVA_ENABLE_LOCAL_LLM":"1","AMEIVA_OLLAMA_MODEL":"qwen3:4b-instruct"})
    def test_47_queue_and_stale_receipt(self):
        with tempfile.TemporaryDirectory() as root:
            daily=cache()
            self.assertEqual(len(SYMBOLS),47)
            for row in daily["rows"]:
                row.update(fixtures(root,row["symbol"]))
            with patch.object(quant,"read",return_value=daily),patch.object(ai,"read",return_value=daily):
                status=quant.cycle(root,AT,batch=47,clock=lambda:AT)
                self.assertEqual(status["coverage"]["computed_by_engine"]["benbsp"],47)
                for i,s in enumerate(SYMBOLS):
                    t=AT+timedelta(seconds=i)
                    result=ai.cycle(root,{},{},"CLOSED",t,response,lambda:t,require_quant=True)
                    self.assertEqual(result.get("symbol"),s,result)
                    self.assertTrue(result["market_inference"],result)
                    self.assertFalse(result["execution_authorized"])
                self.assertEqual(ai.review_state(root,t,daily)["benbsp_reviewed"],47)
                path=folder(root)/"quant_models.json"
                doc=load(path,2_000_000)
                doc["rows"]["MU"]["benbsp"]["symbol"]="AMD"
                write(path,doc)
                self.assertEqual(ai.review_state(root,t,daily)["benbsp_reviewed"],46)
                self.assertEqual(ai.review_state(root,t+timedelta(hours=1),daily)["benbsp_recent"],0)

    def test_matched_option_exits_and_replay(self):
        from astronaut_shadow_r45 import reconcile,replay
        fixture=shadow.Shadow()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        with patch.object(ben,"event_context",return_value=dict(direction=1)):
            fixture.register()
        for offset,bid in [(2,1.98),(1802,2.20),(3602,2.1)]:
            fixture.push(offset,bid)
        out=reconcile(fixture.root,shadow.AT+timedelta(hours=2))
        self.assertEqual(out["ben_exit_pairs"],1)
        self.assertAlmostEqual(out["ben_scaled_minus_fixed_mean"],10)
        self.assertEqual(replay(fixture.root)["status"],"REPLAY_MATCH")

    def test_conflicting_answer_rejected(self):
        case=dict(status=ben.READY,setup="BREAKOUT",direction=1)
        for response_text in ["NO_SETUP","No setup","FAILED_BREAKDOWN"]:
            self.assertFalse(ai.consistent_structure(case,[response_text]))
        self.assertTrue(ai.consistent_structure(case,["The observed breakout conflicts with the slow trend."]))

    def test_short_review_checks_model_and_symbol_constraints(self):
        import verify_benbsp as check
        rows={s:{"benbsp":dict(status=ben.READY,setup="BREAKOUT",regime="FALLING",
                benchmark_confirms=False,momentum_fading=False,matched_paths=0,direction=1,
                trend_conflict=True)} for s in SYMBOLS}
        def fake(path,body,timeout):
            return dict(model=body["model"],done=True,eval_count=4,
                        message=dict(content=json.dumps(dict(limitation="trend_conflict"))))
        def conflicting(path,body,timeout):
            raw=fake(path,body,timeout)
            raw["message"]["content"]='{"limitation":"no_setup"}'
            return raw
        with patch.dict(os.environ,{"AMEIVA_ENABLE_LOCAL_LLM":"1","AMEIVA_OLLAMA_MODEL":"qwen3:4b-instruct"}),patch.object(check,"read_models",return_value={"rows":rows}):
            self.assertEqual(check.check("unused",fake)["count"],47)
            with self.assertRaises(ValueError):
                check.check("unused",conflicting)
            del rows["MU"]
            with self.assertRaises(ValueError):
                check.check("unused",fake)

    def test_policy_and_unverified_levels_are_withheld(self):
        result=dict(invalidation="The threshold is 723.98.",
                    model_assessment="The PASS decision is inconsistent.",
                    structure_assessment="The breakout conflicts with the falling trend.")
        self.assertEqual(ai.screen_narratives(result,tuple(result)),["invalidation","model_assessment"])
        self.assertNotIn("723.98",str(result))
        self.assertNotIn("PASS",str(result))
        self.assertIn("breakout",result["structure_assessment"])
