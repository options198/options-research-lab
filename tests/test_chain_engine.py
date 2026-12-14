import unittest, numpy as np
from historical import DailyQuote
from chain_engine import bs,eligible,scenarios,rank,actual,agg

def quote(**kw):
    d=dict(day='2022-10-03',symbol='SPY',contract='SPY221017C00400000',expiry='2022-10-17',right='C',strike=400.,spot=400.,bid=5.,ask=5.2,bid_size=10,ask_size=10,iv=.25,source='synthetic_eod');d.update(kw);return DailyQuote(**d)
class TestChain(unittest.TestCase):
    def test_expiry(self):self.assertAlmostEqual(float(bs(410,400,0,.25,'C')),10)
    def test_put_call_parity(self):self.assertAlmostEqual(float(bs(410,400,.1,.25,'C')-bs(410,400,.1,.25,'P')),10)
    def test_filter(self):
        self.assertTrue(eligible(quote(),'2022-10-05'));self.assertFalse(eligible(quote(iv=None),'2022-10-05'));self.assertFalse(eligible(quote(ask=10),'2022-10-05'));self.assertFalse(eligible(quote(strike=500),'2022-10-05'))
    def test_future_exclusion(self):
        p=[dict(end='2022-09-30',x=np.zeros(5),y=[0]*6) for _ in range(20)]+[dict(end='2022-10-03',x=np.zeros(5),y=[999]*6)]
        a,u=scenarios(p,'2022-10-03',np.zeros(5));self.assertEqual(len(u),20);self.assertTrue((a==0).all())
    def test_insufficient(self):self.assertIsNone(scenarios([], '2022-10-03',np.zeros(5))[0])
    def test_distribution(self):
        p=np.array([[0,.02,0,0,0,0],[0,-.02,0,0,0,0]]*10);r=rank([quote()],p,1,2)[0];self.assertTrue(-1<=r['p05']<=r['median']<=r['p95']);self.assertTrue(0<=r['pop']<=1);self.assertTrue(r['tail10']<=r['mean_return'])
    def test_deterministic(self):
        p=np.zeros((20,6));self.assertEqual(rank([quote()],p,1,2),rank([quote()],p,1,2));self.assertLess(rank([quote()],p,1,2)[0]['mean_return'],0)
    def test_cost_and_missing(self):
        q=quote();idx={('a',q.contract):q,('b',q.contract):q};self.assertLess(actual(idx,q.contract,'a','b',.10)['pnl'],actual(idx,q.contract,'a','b',.01)['pnl']);r=actual(idx,q.contract,'a','c');self.assertNotIn('pnl',r);self.assertFalse(agg([r])['complete'])
    def test_pass(self):self.assertEqual(actual({},None,'a','b')['pnl'],0)
if __name__=='__main__':unittest.main()
