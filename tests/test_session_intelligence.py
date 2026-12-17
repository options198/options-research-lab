import unittest, copy
from datetime import timedelta
from session_clock import EquitySessionClock
from first_passage import classify, bounds
from american_pricing import american_value, checked_american_value
from event_forecast import forecast, stamp
from test_event_forecast import fixture

class SessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.clock=EquitySessionClock()
    def test_early_close_weekend(self):
        self.assertEqual(self.clock.end('2026-11-27T17:30:00Z',60).isoformat(),'2026-11-30T15:00:00+00:00')
    def test_holiday(self):
        self.assertEqual(self.clock.end('2026-11-25T20:30:00Z',60).isoformat(),'2026-11-27T15:00:00+00:00')
    def test_dst(self):
        self.assertEqual(self.clock.end('2026-03-06T20:30:00Z',60).isoformat(),'2026-03-09T14:00:00+00:00')
    def test_closed(self):
        for x in ('2026-11-26T15:00:00Z','2026-11-27T18:00:00Z','2026-11-28T15:00:00Z'):
            with self.assertRaises(ValueError): self.clock.end(x,60)
    def test_exact_close(self):
        self.assertEqual(self.clock.end('2026-11-27T17:30:00Z',30).hour,18)
    def test_naive_time(self):
        with self.assertRaises(ValueError): self.clock.end('2026-11-27T17:30:00',60)
    def test_session_forecast(self):
        rows=fixture(100); clean=[]
        for r in rows:
            try: ends={h:self.clock.end(r['decision_at'],h) for h in self.clock.horizons}
            except ValueError: continue
            r['horizon_basis']=self.clock.basis
            r['outcomes']={str(h):dict(r['outcomes']['60'],horizon_basis=self.clock.basis,observed_at=end.isoformat(),available_at=(end+timedelta(minutes=1)).isoformat()) for h,end in ends.items()}
            clean.append(r)
        out=forecast(clean,clean[-1],390,clock=self.clock)
        self.assertEqual(out['status'],'RESEARCH_DISTRIBUTION'); self.assertEqual(out['target_at'],self.clock.end(clean[-1]['decision_at'],390).isoformat())
        # Old elapsed inputs cannot be mislabeled as regular-session training.
        bad=copy.deepcopy(clean);bad[0]['outcomes']['390']['horizon_basis']='elapsed_utc'
        self.assertEqual(forecast(bad,bad[-1],390,clock=self.clock)['reason'],'invalid_training_records')
    def test_mixed_query(self):
        a=fixture()
        with self.assertRaises(ValueError): forecast(a,a[-1],60,clock=self.clock)

class PassageTests(unittest.TestCase):
    def setUp(self):
        self.clock=EquitySessionClock();self.at='2026-11-27T17:30:00Z'; self.ends=self.clock.grid(self.at,3)
        self.bars=[dict(symbol='XYZ',end_at=t.isoformat(),available_at=t.isoformat(),open=100,close=100,low=99.5,high=100.5,verified=True,rights_cleared=True,source_id='fixture',fingerprint='synthetic') for t in self.ends]
    def run_path(self): return classify(self.clock,self.at,3,100,.02,.02,self.bars,observed_by=self.ends[-1].isoformat(),symbol="XYZ")
    def test_bearish_target(self):
        self.bars[1]["low"]=97
        r=classify(self.clock,self.at,3,100,.02,.02,self.bars,observed_by=self.ends[-1].isoformat(),symbol="XYZ",direction="down")
        self.assertEqual(r["status"],"TARGET")
    def test_wrong_symbol(self):
        self.bars[1]["symbol"]="OTHER"
        with self.assertRaises(ValueError): self.run_path()
    def test_target(self):
        self.bars[1]['high']=103; self.assertEqual(self.run_path()['status'],'TARGET');self.assertEqual(self.run_path()['observed_trading_minutes'],2)
    def test_stop(self):
        self.bars[1]['low']=97; self.assertEqual(self.run_path()['status'],'STOP')
    def test_both(self):
        self.bars[1].update(high=103,low=97);self.assertEqual(self.run_path()['status'],'AMBIGUOUS')
    def test_open_barrier_precedence(self):
        for direction,opening,expected in [('up',103,'TARGET'),('up',97,'STOP'),('down',97,'TARGET'),('down',103,'STOP')]:
            with self.subTest(direction=direction,opening=opening):
                self.bars[1].update(open=opening,high=104,low=96)
                r=classify(self.clock,self.at,3,100,.02,.02,self.bars,observed_by=self.ends[-1].isoformat(),symbol="XYZ",direction=direction)
                self.assertEqual(r['status'],expected)
                self.assertFalse(r['live_authorized'])
                self.assertFalse(r['exact_touch_time_known'])
    def test_invalid_path_horizon(self):
        for minutes in (0,-1,True,10001,1.5):
            with self.subTest(minutes=minutes), self.assertRaises(ValueError):
                classify(self.clock,self.at,minutes,100,.02,.02,self.bars,observed_by=self.ends[-1].isoformat(),symbol="XYZ")
    def test_gap(self):
        self.bars[2]['high']=103; self.bars.pop(1); self.assertEqual(self.run_path()['status'],'UNRESOLVED')
    def test_unavailable(self):
        self.bars[0]['available_at']='2026-11-30T15:00:00Z';self.assertEqual(self.run_path()['status'],'UNRESOLVED')
    def test_no_touch(self): self.assertEqual(self.run_path()['status'],'NO_TOUCH')
    def test_bounds(self):
        r=bounds([{'status':x} for x in ('TARGET','STOP','AMBIGUOUS','UNRESOLVED','NO_TOUCH')]);self.assertEqual(r['target_lower'],.2);self.assertEqual(r['target_upper'],.6)
    def test_duplicate(self):
        self.bars.append(self.bars[0]);
        with self.assertRaises(ValueError): self.run_path()

class PricingTests(unittest.TestCase):
    def test_expiry(self): self.assertEqual(american_value(90,100,0,.3,.05,0,'P'),10)
    def test_call_benchmark(self):
        # Standard European BSM benchmark at S=K=100, 1 yr, 20% vol, 5% rate, no dividends.
        self.assertAlmostEqual(checked_american_value(100,100,1,.2,.05,0,'C'),10.4506,delta=.02)
    def test_early_exercise(self): self.assertAlmostEqual(checked_american_value(50,100,.5,.2,.05,0,'P'),50,delta=.001)
    def test_dividend_call(self): self.assertGreaterEqual(checked_american_value(120,100,.25,.2,.05,.20,'C'),20-1e-8)
    def test_invalid_side(self):
        with self.assertRaises(ValueError): american_value(100,100,1,.2,.05,0,'X')

if __name__=='__main__':unittest.main()
