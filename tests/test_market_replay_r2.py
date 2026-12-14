import unittest
from datetime import timedelta
from copy import deepcopy
from event_forecast import stamp
from session_clock import EquitySessionClock
from iv_surface import Surface, scenario_ivs
from earnings_vintage import compare
from empirical_contract import research_rank
from test_empirical_contract import setup

def surface(symbol,t,iv=.4):
    return dict(symbol=symbol,observed_at=t.isoformat(),available_at=t.isoformat(),
        verified=True,rights_cleared=True,source_id="fixture",fingerprint="fixture",
        basis="LOG_SPOT_MONEYNESS_CALENDAR_DAYS_V1",
        log_moneyness=[-.5,0.,.5],days=[1.,14.,60.],
        iv={s:[[iv]*3 for _ in range(3)] for s in ("C","P")})

class SurfaceTests(unittest.TestCase):
    def test_flat(self):
        t=stamp("2025-01-02T15:00:00Z")
        x=Surface(surface("XYZ",t),symbol="XYZ",observed_at=t,cutoff=t)
        self.assertAlmostEqual(x.iv("C",.1,7),.4)
        with self.assertRaises(ValueError):x.iv("C",.6,7)
    def test_calendar_variance(self):
        t=stamp("2025-01-02T15:00:00Z"); r=surface("XYZ",t)
        r["iv"]["C"][0]=[3.]*3;r["iv"]["C"][1]=[.03]*3
        with self.assertRaises(ValueError): Surface(r,symbol="XYZ",observed_at=t,cutoff=t)
    def test_surface_future(self):
        t=stamp("2025-01-02T15:00:00Z");r=surface("XYZ",t)
        r["available_at"]=(t+timedelta(seconds=1)).isoformat()
        with self.assertRaises(ValueError): Surface(r,symbol="XYZ",observed_at=t,cutoff=t)
    def test_surface_pair_rank(self):
        a,q,m,c=setup();t=stamp(q["decision_at"]);current=Surface(surface(q["issuer"],t),symbol=q["issuer"],observed_at=t,cutoff=t)
        pairs={}
        for row in a[:-1]:
            d=stamp(row["decision_at"]);e=d+timedelta(hours=1);s=row["issuer"]
            pairs[row["id"]]=(Surface(surface(s,d),symbol=s,observed_at=d,cutoff=d),Surface(surface(s,e,.38),symbol=s,observed_at=e,cutoff=e))
        r=research_rank(a,q,m,c,60,surface=current,surface_pairs=pairs)
        self.assertEqual(len(r["ranked"]),4)
        self.assertTrue(all(abs(p["future_iv"]-.38)<1e-9 for x in r["ranked"] for p in x["paths"]))
        self.assertFalse(r["live_authorized"])
    def test_american_rank(self):
        a,q,m,c=setup()
        for x in c:x.update(exercise_style="american",discrete_dividend_risk=False)
        r=research_rank(a,q,m,c,60,pricing="american")
        self.assertGreater(len(r["ranked"]),0);self.assertEqual(r["pricing"],"american")
    def test_discrete_dividend_gate(self):
        a,q,m,c=setup()
        for x in c:x.update(exercise_style="american",discrete_dividend_risk=True)
        self.assertEqual(len(research_rank(a,q,m,c,60,pricing="american")["rejected"]),4)
    def test_session_basis_rejected(self):
        with self.assertRaises(ValueError):research_rank(*setup(),60,clock=EquitySessionClock())

class EarningsTests(unittest.TestCase):
    def inputs(self):
        a=dict(issuer="XYZ",period="2025Q1",metric="diluted_eps",accounting_basis="GAAP",unit="USD",share_basis="split_adjusted_v1",kind="actual",value=2.,asof="2025-04-01T15:00:00Z",available_at="2025-04-01T15:00:00Z",verified=True,rights_cleared=True,source_id="fixture",fingerprint="fixture")
        e=dict(a,kind="analyst_consensus",value=1.6,asof="2025-03-31T15:00:00Z",available_at="2025-03-31T15:00:00Z")
        return a,e
    def evaluate(self,a,e):
        return compare(a,e,event_at="2025-04-01T15:00:00Z",decision_at="2025-04-01T15:01:00Z")
    def test_surprise(self):
        r=self.evaluate(*self.inputs());self.assertAlmostEqual(r["relative_surprise"],.25);self.assertTrue(r["eps_consensus_feature_eligible"])
    def test_guidance_not_consensus(self):
        a,e=self.inputs();e["kind"]="issuer_guidance_midpoint";self.assertFalse(self.evaluate(a,e)["eps_consensus_feature_eligible"])
    def test_revision_leakage(self):
        a,e=self.inputs();e["available_at"]=a["available_at"]
        with self.assertRaises(ValueError):self.evaluate(a,e)
    def test_mismatch(self):
        a,e=self.inputs();e["accounting_basis"]="non-GAAP"
        with self.assertRaises(ValueError):self.evaluate(a,e)
    def test_near_zero(self):
        a,e=self.inputs();e["value"]=.01;self.assertIsNone(self.evaluate(a,e)["relative_surprise"])
