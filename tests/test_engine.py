import unittest,tempfile,os
from dataclasses import replace
from datetime import timedelta
from engine import *
from demo import generate
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            p=os.path.join(d,'data.csv'); generate(p); cls.rows=load(p)
        cls.cfg=Config(); cls.a=cls.rows[0]; cls.b=next(q for q in cls.rows if q.contract==cls.a.contract and q.asof>cls.a.asof)
    def test_cost(self):
        b=replace(self.b,bid=self.a.ask,ask=self.a.ask+.1)
        self.assertLess(realized(self.a,b,self.cfg).pnl,0)
    def test_stale(self): self.assertFalse(replace(self.a,quote_at=self.a.asof-timedelta(minutes=2)).valid())
    def test_future_feature(self): self.assertFalse(replace(self.a,feature_at=self.a.asof+timedelta(seconds=1)).valid())
    def test_crossed(self): self.assertFalse(replace(self.a,bid=self.a.ask+.01).valid())
    def test_no_future(self):
        hist,_=label(self.rows,self.cfg); e=estimate(self.a,list(hist.values()),self.cfg); self.assertEqual(e['status'],'PASS'); self.assertEqual(e['sample_days'],0)
    def test_missing_exit(self):
        out,missing=label([self.a],self.cfg); self.assertFalse(out); self.assertTrue(missing)
    def test_zero_bid(self): self.assertEqual(realized(self.a,replace(self.b,bid=0),self.cfg).ret,-1)
    def test_replay(self):
        r=replay(self.rows,self.cfg); self.assertFalse(r['production_authorized']); self.assertEqual(r['mode'],'SYNTHETIC_SOFTWARE_TEST'); self.assertGreater(r['resolved_trades'],0)
        dates=[timestamp(x['asof']) for x in r['records']]; self.assertTrue(all(b-a>timedelta(minutes=self.cfg.horizon_minutes) for a,b in zip(dates,dates[1:])))
if __name__=='__main__': unittest.main()
