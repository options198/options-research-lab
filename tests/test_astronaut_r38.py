import tempfile,unittest,json,os
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
import numpy as np
from ameiva_integrity import calendar
from astronaut_research_cache import SYMBOLS,folder,write
from astronaut_quant_r38 import compute,cycle,read_models,ledger,track,series,stock_analogs,daily_variance,VERSION
from astronaut_ticker_ai import cycle as qwen_cycle,review_state,observed_inputs
from test_astronaut_r36 import cache as qwen_cache,transport,market

AT=datetime(2026,12,19,3,tzinfo=timezone.utc)
def fixtures(root,symbol,captured=AT,end="2026-12-18",n=320):
    cal=calendar()
    dates=[x.date().isoformat() for x in cal.sessions_in_range("2024-01-02",end)][-n:]
    j=np.arange(len(dates),dtype=float)
    # Synthetic test-only path. Production never uses this generator.
    price=100*np.exp(.0006*j+.035*np.sin(j/5)+.02*np.cos(j/17))
    bars=[dict(session=d,close=float(p),open=float(p*.999),high=float(p*1.01),low=float(p*.99),
               raw_close=float(p),raw_high=float(p*1.01),raw_low=float(p*.99),volume=100000.) for d,p in zip(dates,price)]
    write(folder(root)/(symbol+".json"),dict(bars=bars,captured_at=captured.isoformat(),headlines=[]))
    return dict(symbol=symbol,last_session=dates[-1],captured_at=captured.isoformat(),daily_bars=len(bars),
                raw_close=float(price[-1]),benchmark="QQQ" if symbol!="QQQ" else "SPY",status="COMPLETED_SESSION_CONTEXT")

class Quant(unittest.TestCase):
    def test_real_shape_computes_and_gates(self):
        with tempfile.TemporaryDirectory() as root:
            row=fixtures(root,"NVDA");fixtures(root,"QQQ")
            r=compute(root,row,AT)
            self.assertEqual(r["status"],"MODELS_COMPUTED")
            self.assertEqual(r["trend"]["status"],"RESEARCH")
            self.assertEqual(r["relative_strength"]["status"],"ALIGNED_BETA_RESIDUAL")
            self.assertIn("EWMA94",r["volatility"]["daily_variance"])
            self.assertFalse(r["calibrated"]);self.assertFalse(r["execution_authorized"])
            self.assertIn("REQUIRES",r["gated_engines"]["empirical_contract"])
            with self.assertRaises(ValueError):series(root,"NVDA",AT-timedelta(seconds=1),row)
            with self.assertRaises(ValueError):series(root,"NVDA",AT,dict(row,daily_bars=319))
    def test_no_fabricated_analog_support(self):
        self.assertEqual(stock_analogs([100]*200,1)["status"],"UNSUPPORTED_FEATURE_REGIME")
        self.assertEqual(daily_variance([100]*10)["status"],"WARMUP")
    def test_freeze_then_actual_settlement_and_dedup(self):
        with tempfile.TemporaryDirectory() as root:
            row=fixtures(root,"NVDA");fixtures(root,"QQQ")
            model=compute(root,row,AT)
            track(root,model,AT);track(root,model,AT)
            self.assertEqual(ledger(root,AT)["frozen"],1);self.assertEqual(ledger(root,AT)["resolved"],0)
            later=datetime(2026,12,22,1,tzinfo=timezone.utc)
            row2=fixtures(root,"NVDA",captured=later,end="2026-12-21",n=321)
            new=compute(root,row2,later);track(root,new,later);track(root,new,later)
            stats=ledger(root,later)
            self.assertEqual(stats["resolved"],1);self.assertEqual(stats["frozen"],2)
            self.assertEqual(stats["variance_qlike"]["EWMA94"]["n"],1)
            self.assertEqual(ledger(root,AT)["resolved"],0)
    def test_does_not_backdate_forecast_after_target_opens(self):
        with tempfile.TemporaryDirectory() as root:
            row=fixtures(root,"NVDA");fixtures(root,"QQQ")
            t=datetime(2026,12,21,15,tzinfo=timezone.utc)
            track(root,compute(root,row,t),t)
            self.assertEqual(ledger(root,t)["frozen"],0)
    def test_all_watchlist_progress_no_new_data_calls(self):
        with tempfile.TemporaryDirectory() as root:
            rows=[fixtures(root,s) for s in SYMBOLS]
            data={"rows":rows}
            with patch("astronaut_quant_r38.read",return_value=data):
                for i in range(len(rows)):
                    cycle(root,AT,batch=1,clock=lambda:AT)
                m=read_models(root,AT,data)
                self.assertEqual(m["computed"],len(SYMBOLS))
                self.assertEqual(len(m["rows"]),len(SYMBOLS))
                self.assertEqual(ledger(root,AT)["frozen"],len(SYMBOLS))
    def test_existing_intraday_models_only_on_aligned_fresh_data(self):
        t=datetime(2026,12,18,17,tzinfo=timezone.utc);end=(t-timedelta(seconds=20)).isoformat()
        def row(s,sector,ch,m5,m15):
            return dict(ticker=s,sector=sector,fresh=True,current_session="REGULAR",session_class="REGULAR",
                        bar_end_at=end,price=101.,change=ch,momentum_5m_pct=m5,momentum_15m_pct=m15,
                        vwap_est=100.,opening_low=98.,opening_high=100.)
        rows=[row("SPY","MARKET",.5,.1,.2),row("QQQ","MARKET",.6,.15,.3),row("SMH","MARKET",1.,.2,.3),row("NVDA","SEMIS",2.,.4,.6)]
        input=observed_inputs(qwen_cache(),{"rows":rows},{},"NVDA",t,{"stocks":[],"options":[]})
        self.assertIn("tape_NVDA",input)
        self.assertEqual(input["tape_NVDA"]["market_regime"],"RISK_ON_TAPE")
        self.assertEqual(input["tape_NVDA"]["relative_state"]["momentum_state"],"ALIGNED_STRENGTH")
        self.assertEqual(input["tape_NVDA"]["structure_hypothesis"]["hypothesis"],"BULLISH_CONTINUATION_RESEARCH")
        self.assertFalse(input["tape_NVDA"]["execution_authorized"])
        rows[1]["bar_end_at"]=(t-timedelta(seconds=40)).isoformat()
        self.assertNotIn("tape_NVDA",observed_inputs(qwen_cache(),{"rows":rows},{},"NVDA",t,{"stocks":[],"options":[]}))
    @patch.dict(os.environ,{"AMEIVA_ENABLE_LOCAL_LLM":"1","AMEIVA_OLLAMA_MODEL":"qwen3:4b"})
    def test_qwen_requires_model_source_and_counts_exact_version(self):
        with tempfile.TemporaryDirectory() as root:
            daily=qwen_cache();rows=daily["rows"];t=datetime(2026,12,18,17,tzinfo=timezone.utc)
            row=rows[0]
            quant=dict(symbol=row["symbol"],status="MODELS_COMPUTED",version=VERSION,
                       history_fingerprint="fixture-test-only",benchmark_captured_at=None,
                       computed_at=t.isoformat(),daily_captured_at=row["captured_at"],last_session=row["last_session"])
            with patch("astronaut_ticker_ai.read",return_value=daily):
                r=qwen_cycle(root,market(t),{},"REGULAR",t,transport,lambda:t,require_quant=True)
                self.assertFalse(r["market_inference"])
                write(folder(root)/"quant_models.json",{"rows":{row["symbol"]:quant}})
                def quant_transport(path,body,timeout):
                    answer=transport(path,body,timeout)
                    obj=json.loads(answer["message"]["content"]);obj["model_assessment"]="The daily trend and volatility require a countercase."
                    answer["message"]["content"]=json.dumps(obj);return answer
                def omit(path,body,timeout):
                    answer=quant_transport(path,body,timeout)
                    obj=json.loads(answer["message"]["content"]);obj["sources"]=[s for s in obj["sources"] if not s.startswith("quant_")]
                    answer["message"]["content"]=json.dumps(obj);return answer
                r=qwen_cycle(root,market(t),{},"REGULAR",t,omit,lambda:t,require_quant=True)
                self.assertFalse(r["market_inference"])
                t+=timedelta(seconds=31)
                r=qwen_cycle(root,market(t),{},"REGULAR",t,quant_transport,lambda:t,require_quant=True)
                self.assertTrue(r["market_inference"]);self.assertEqual(review_state(root,t,daily)["model_integrated_reviewed"],1)
                write(folder(root)/"quant_models.json",{"rows":{row["symbol"]:dict(quant,history_fingerprint="changed")}})
                self.assertEqual(review_state(root,t,daily)["model_integrated_reviewed"],0)
if __name__=="__main__":unittest.main()
