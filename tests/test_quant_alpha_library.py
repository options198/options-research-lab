import unittest
from datetime import datetime,timedelta,timezone
import numpy as np
from quant_alpha_library import causal_trend,analog_distribution,sector_residual,ensemble_weights

T=datetime(2025,1,1,tzinfo=timezone.utc)
def bars(n):
    return [dict(end_at=T+timedelta(days=i),available_at=T+timedelta(days=i),close=100*np.exp(.01*i)) for i in range(n)]
def history(n):
    return [dict(session_id=str(i),feature_at=T+timedelta(days=i),available_at=T+timedelta(days=i),label_at=T+timedelta(days=i,hours=1),label_available_at=T+timedelta(days=i,hours=2),features=[i/100],**{"return":i/1000,"iv_change":-i/1000}) for i in range(n)]
class QuantAlphaTests(unittest.TestCase):
    def test_trend_linear(self):
        for window in (3,4,20,60):
            r=causal_trend(bars(90),T+timedelta(days=90),window=window)
            self.assertAlmostEqual(r["trend_log"],np.log(100)+.89,places=7)
            self.assertAlmostEqual(r["trend_spread"],.075,places=7)
    def test_trend_dense_reference(self):
        b=bars(40)
        for i,r in enumerate(b):r["close"]*=np.exp(.03*np.sin(i))
        for n in (3,4,12):
            p=np.log([r["close"] for r in b][-n:])
            D=np.diff(np.eye(n),n=2,axis=0)
            expected=np.linalg.solve(np.eye(n)+1600*D.T@D,p)[-1]
            self.assertAlmostEqual(causal_trend(b,T+timedelta(days=40),window=n)["trend_log"],expected,places=8)
    def test_future_bar(self):
        with self.assertRaises(ValueError):causal_trend(bars(90),T)
    def test_warmup(self):
        self.assertEqual(causal_trend(bars(3),T+timedelta(days=3))["status"],"PASS")
    def test_analog_joint_and_future(self):
        t=T+timedelta(days=50)
        q=dict(decision_at=t,feature_at=t,available_at=t,features=[.25])
        a=analog_distribution(history(50),q)
        b=analog_distribution(history(100),q)
        self.assertEqual(a,b)
        self.assertEqual(a["status"],"RESEARCH")
        self.assertTrue(all(x==-y for x,y in a["joint_scenarios"]))
        q["features"]=[100.]
        self.assertEqual(analog_distribution(history(50),q)["reason"],"out_of_distribution")
    def test_analog_duplicate(self):
        t=T+timedelta(days=50);h=history(50)
        with self.assertRaises(ValueError):analog_distribution(h+[h[0]],dict(decision_at=t,feature_at=t,available_at=t,features=[.25]))
    def test_sector(self):
        x=np.linspace(-.02,.02,30);y=2*x+.001;y[-1]+=.03
        self.assertAlmostEqual(sector_residual(y,x,ridge=1e-12)["residual"],.03,places=7)
    def test_ensemble(self):
        f={"a":"trend","b":"trend","c":"catalyst","d":"vol"}
        rows=[dict(slot_id=str(i),label_available_at=T+timedelta(days=i),returns={"a":.01,"b":.01,"c":.005*(-1)**i,"d":.003}) for i in range(80)]
        r=ensemble_weights(rows,T+timedelta(days=90),f)
        self.assertEqual(r["status"],"RESEARCH")
        w=r["weights"]
        self.assertAlmostEqual(sum(w.values()),1)
        self.assertLessEqual(w["a"]+w["b"],.5000001)
        self.assertFalse(r["live_authorized"])
    def test_missing_arm(self):
        with self.assertRaises(ValueError):ensemble_weights([dict(slot_id="x",label_available_at=T,returns={"a":0})],T+timedelta(days=1),{"a":"x","b":"y"})
if __name__=="__main__":unittest.main()
