import unittest, copy
from catalyst_engine import analyze, option_value

def fixture():
    t='2026-01-05T15:00:00Z'; prev='2026-01-05T14:59:50Z'; earlier='2026-01-05T14:55:00Z'
    base=dict(source_id='synthetic',fingerprint='synthetic-fixture',published_at=earlier,captured_at=prev)
    event=dict(base,issuer='XYZ',thesis='Hypothetical earnings revision',public=True,rights_cleared=True,old_eps=4,spot_before=95)
    market=dict(base,symbol='XYZ',decision_at=t,quote_at=prev,spot=100,rate=.04,dividend_yield=0)
    scenarios=[dict(name=n,weight=w,forward_eps=e,multiple=25,convergence=.4,iv_shift=v) for n,w,e,v in [('bear',.25,3.6,-.05),('base',.5,4.4,-.02),('bull',.25,5,.03)]]
    contracts=[]
    for k,side in [(100,'C'),(105,'C'),(100,'P'),(95,'P')]:
        mid=option_value(100,k,14/365,.4,.04,0,side)
        contracts.append(dict(base,id=f'XYZ-{side}-{k}',symbol='XYZ',side=side,strike=k,expires_at='2026-01-19T15:00:00Z',quote_at=prev,multiplier=100,standard_deliverable=True,iv_valid=True,quote_verified=True,rights_cleared=True,bid=mid-.03,ask=mid+.03,iv=.4,bid_size=10,ask_size=10))
    return event,market,scenarios,contracts

class CatalystTests(unittest.TestCase):
    def test_demo(self):
        r=analyze(*fixture());self.assertEqual(len(r['ranked']),4);self.assertEqual(r['decision'],'PASS');self.assertFalse(r['calibrated'])
    def test_future_event(self):
        e,m,s,q=fixture();e['captured_at']='2026-01-06T15:00:00Z'
        with self.assertRaises(ValueError): analyze(e,m,s,q)
    def test_stale_underlying(self):
        e,m,s,q=fixture();m['quote_at']='2026-01-05T14:00:00Z'
        with self.assertRaises(ValueError): analyze(e,m,s,q)
    def test_bad_weights(self):
        e,m,s,q=fixture();s[0]['weight']=.1
        with self.assertRaises(ValueError): analyze(e,m,s,q)
    def test_no_downside(self):
        e,m,s,q=fixture();s[0]['forward_eps']=4.2
        with self.assertRaises(ValueError): analyze(e,m,s,q)
    def test_bad_iv(self):
        e,m,s,q=fixture();q[0]['iv_valid']=False;self.assertEqual(len(analyze(e,m,s,q)['ranked']),3)
    def test_stale_contract(self):
        e,m,s,q=fixture();q[0]['quote_at']='2026-01-05T14:00:00Z';self.assertEqual(len(analyze(e,m,s,q)['rejected']),1)
    def test_cost_stress(self):
        for r in analyze(*fixture())['ranked']: self.assertLessEqual(r['stress_ev'],r['scenario_ev'])
    def test_rights(self):
        e,m,s,q=fixture();e['rights_cleared']=False
        with self.assertRaises(ValueError): analyze(e,m,s,q)
    def test_expiry_intrinsic(self):
        self.assertEqual(option_value(105,100,0,.4,.04,0,'C'),5)
    def test_wrong_multiplier(self):
        e,m,s,q=fixture();q[0]['multiplier']=10;self.assertEqual(len(analyze(e,m,s,q)['rejected']),1)
    def test_duplicate(self):
        e,m,s,q=fixture();q.append(copy.deepcopy(q[0]));self.assertEqual(len(analyze(e,m,s,q)['rejected']),1)
