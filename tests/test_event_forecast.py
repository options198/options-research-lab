import unittest, copy, random
from datetime import datetime,timedelta,timezone
from event_forecast import forecast,walk_forward, HORIZONS

def fixture(n=100,signal=True):
    rng=random.Random(719); rows=[]
    for i in range(n):
        t=datetime(2024,1,1,15,tzinfo=timezone.utc)+timedelta(days=3*i)
        surprise=rng.choice([-1,1])*(.1+rng.random()*.1)
        vals=dict(reaction=rng.gauss(0,.01),relative_strength=rng.gauss(0,.01),realized_vol=.2+rng.random()*.1,eps_surprise=surprise,guidance_revision=surprise*.7+rng.gauss(0,.01))
        f={k:dict(value=v,asof=t.isoformat(),available_at=t.isoformat(),source_id='fixture',fingerprint='synthetic') for k,v in vals.items()}
        outcomes={}
        for h in HORIZONS:
            z=t+timedelta(minutes=h)
            outcomes[str(h)]=dict(observed_at=z.isoformat(),available_at=(z+timedelta(minutes=1)).isoformat(),log_return=(surprise*.2 if signal else 0)+rng.gauss(0,.01),iv_change=-abs(surprise)*.1+rng.gauss(0,.005),source_id='fixture',fingerprint='synthetic',verified=True)
        rows.append(dict(id=str(i),issuer='XYZ',kind='earnings',source_id='fixture',fingerprint=f'synthetic-event-{i}',public=True,rights_cleared=True,published_at=t.isoformat(),captured_at=t.isoformat(),decision_at=t.isoformat(),features=f,outcomes=outcomes))
    return rows

class EventTests(unittest.TestCase):
    def test_distribution(self):
        a=fixture(); r=forecast(a,a[-1],60);self.assertEqual(r['status'],'RESEARCH_DISTRIBUTION');self.assertAlmostEqual(sum(p['weight'] for p in r['paths']),1);self.assertFalse(r['live_authorized']);self.assertFalse(r['calibrated'])
    def test_future_records_ignored(self):
        a=fixture();q=a[70];r=forecast(a,q,60);a[90]['features']={};a[90]['outcomes']={};self.assertEqual(r,forecast(a,q,60))
    def test_future_label_ignored(self):
        a=fixture();q=a[-1];a[30]['outcomes']['60']['available_at']=q['decision_at'];r=forecast(a,q,60);a[30]['outcomes']['60']['log_return']=float('nan');self.assertEqual(r,forecast(a,q,60))
    def test_query_label_ignored(self):
        a=fixture();q=a[-1];r=forecast(a,q,60);q['outcomes']={};self.assertEqual(r,forecast(a,q,60))
    def test_query_leakage(self):
        a=fixture();a[-1]['features']['eps_surprise']['available_at']='2026-01-01T00:00:00Z'
        with self.assertRaises(ValueError): forecast(a,a[-1],60)
    def test_wrong_label_time(self):
        a=fixture();a[1]['outcomes']['60']['observed_at']=a[1]['decision_at'];self.assertEqual(forecast(a,a[-1],60)['reason'],'invalid_training_records')
    def test_missing_history(self):
        a=fixture(10);self.assertEqual(forecast(a,a[-1],60)['reason'],'insufficient_mature_days')
    def test_out_of_support(self):
        a=fixture();a[-1]['features']['eps_surprise']['value']=100;self.assertEqual(forecast(a,a[-1],60)['reason'],'out_of_support')
    def test_duplicate(self):
        a=fixture();self.assertEqual(forecast(a+[copy.deepcopy(a[1])],a[-1],60)['reason'],'invalid_training_records')
    def test_duplicate_release(self):
        a=fixture();a[2]['fingerprint']=a[1]['fingerprint'];self.assertEqual(forecast(a,a[-1],60)['reason'],'invalid_training_records')
    def test_rights(self):
        a=fixture();a[-1]['rights_cleared']=False
        with self.assertRaises(ValueError): forecast(a,a[-1],60)
    def test_horizons(self):
        a=fixture();self.assertNotEqual(forecast(a,a[-1],60)['paths'],forecast(a,a[-1],2880)['paths'])
    def test_walk_forward(self):
        a=fixture();r=walk_forward(a,60,test_start=a[70]['decision_at']);self.assertEqual(r['opportunities'],30);self.assertGreater(r['common'],0);self.assertFalse(r['live_authorized'])
    def test_invalid_horizon(self):
        a=fixture();
        with self.assertRaises(ValueError): forecast(a,a[-1],123)
    def test_curve(self):
        from event_forecast import forecast_curve
        a=fixture();r=forecast_curve(a,a[-1]);self.assertEqual(len(r['horizons']),3);self.assertFalse(r['first_passage_estimated'])
        for h in r['horizons']:
            self.assertLessEqual(h['up_at_least_weight']+h['down_at_least_weight'],1+1e-8)
