import unittest
from datetime import timedelta
from unittest.mock import patch
import numpy as np
from session_clock import EquitySessionClock
from volatility_intelligence import (BASIS, ARMS, MIN_HISTORY, forecast_variance,
                                     walk_forward, qlike, _har, _garch)

class VolatilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clock=EquitySessionClock()
        cal=cls.clock.calendar
        rng=np.random.default_rng(42)
        cls.rows=[]
        h=.0001
        for i,s in enumerate(cal.sessions_in_range("2024-01-02","2024-08-30")[:125]):
            r=float(rng.normal()*np.sqrt(h))
            rv=float(h*(.7+.6*rng.random()))
            cls.rows.append(dict(symbol="SYN",source_id="fixture",session=s.date().isoformat(),
                basis=BASIS,fingerprint=f"fixture-{i}",verified=True,rights_cleared=True,
                complete=True,rv=rv,close_return=r,
                available_at=(cal.session_close(s).to_pydatetime()+timedelta(minutes=5)).isoformat()))
            h=.00001+.1*r*r+.8*h
    def setUp(self):
        self.panel=[dict(r) for r in self.rows]
    def at(self,panel):
        return self.clock.calendar.session_close(panel[-1]["session"]).to_pydatetime()+timedelta(minutes=30)
    def forecast(self,panel):
        return forecast_variance(panel,self.at(panel),clock=self.clock)
    def test_all_arms(self):
        p=self.panel[:110]
        r=self.forecast(p)
        self.assertEqual(r["status"],"RESEARCH")
        self.assertEqual(set(r["forecasts"]),set(ARMS))
        self.assertAlmostEqual(r["forecasts"]["LAST_RV"],p[-1]["rv"])
        self.assertAlmostEqual(r["forecasts"]["MEAN22"],np.mean([x["rv"] for x in p[-22:]]))
        self.assertFalse(r["live_authorized"])
        self.assertFalse(r["calibrated"])
    def test_har_constant(self):
        self.assertAlmostEqual(_har(np.full(110,.0002)),.0002,places=12)
    def test_garch_positive(self):
        v=_garch(np.array([x["close_return"] for x in self.panel]))
        self.assertIsNotNone(v)
        self.assertGreater(v,0)
    def test_warmup(self):
        self.assertEqual(self.forecast(self.panel[:MIN_HISTORY-1])["reason"],"warmup")
    def test_future_availability(self):
        p=self.panel[:110]
        p[10]["available_at"]=(self.at(p)+timedelta(seconds=1)).isoformat()
        with self.assertRaises(ValueError):self.forecast(p)
    def test_future_session(self):
        with self.assertRaises(ValueError):
            forecast_variance(self.panel[:111],self.at(self.panel[:110]),clock=self.clock)
    def test_missing_session(self):
        with self.assertRaises(ValueError):self.forecast(self.panel[:20]+self.panel[21:110])
    def test_provenance_and_basis(self):
        for key,value in [("verified",False),("rights_cleared",False),("complete",False),
                          ("basis","CLOSE_ONLY"),("source_id","different"),("rv",float("nan"))]:
            p=[dict(x) for x in self.panel[:110]]
            p[4][key]=value
            with self.assertRaises(ValueError):self.forecast(p)
    def test_qlike(self):
        self.assertAlmostEqual(qlike(.001,.001),0.)
        self.assertGreater(qlike(.001,.002),0.)
        with self.assertRaises(ValueError):qlike(0,.001)
    def study(self,p):
        return walk_forward(p,first_target=p[110]["session"],last_target=p[112]["session"],
                            data_kind="SYNTHETIC",clock=self.clock)
    def test_common_cohort_and_future_mutation(self):
        p=self.panel
        a=self.study(p)
        self.assertEqual((a["planned"],a["scored"]),(3,3))
        self.assertEqual(set(a["mean_qlike"]),set(ARMS))
        self.assertFalse(a["independent_holdout_verified"])
        p[110]["rv"]*=2
        b=self.study(p)
        self.assertEqual(a["records"][0]["forecast"],b["records"][0]["forecast"])
        self.assertNotEqual(a["records"][0]["actual"],b["records"][0]["actual"])
    def test_incomplete_cohort(self):
        p=self.panel
        p[109]["available_at"]=(self.at(p[:110])+timedelta(minutes=1)).isoformat()
        r=self.study(p)
        self.assertEqual(r["status"],"INCOMPLETE")
        self.assertEqual(r["mean_qlike"],{})
        self.assertEqual(r["records"][0]["reason"],"late_history")
    def test_optimizer_failure(self):
        with patch("volatility_intelligence._garch",return_value=None):
            r=self.forecast(self.panel[:110])
        self.assertEqual(r["reason"],"invalid_arm")
        self.assertEqual(r["forecasts"],{})

if __name__=="__main__":
    unittest.main()
