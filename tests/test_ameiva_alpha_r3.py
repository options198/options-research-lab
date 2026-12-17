import unittest
from datetime import datetime,timedelta,timezone
from ameiva_alpha_r3 import catalyst_discrepancy,structure,paired_direction,premium_residual
from ameiva_moomoo_capture_r3 import normalize
from ameiva_policy_r3 import rsi_wilder,reversal_baseline

def t(h,m=0):return datetime(2026,12,16,h,m,tzinfo=timezone.utc).isoformat()
def evidence(**kw):
    return dict({"source_id":"fixture","fingerprint":"synthetic","rights_cleared":True},**kw)

class R3(unittest.TestCase):
    def test_catalyst(self):
        common=dict(issuer="MU",period="Q1",metric="EPS",unit="USD",basis="adjusted")
        e=evidence(**common,kind="consensus",value=2,historical_surprise_scale=.25,
                   published_at=t(14),captured_at=t(14,1),scale_available_at=t(13))
        a=evidence(**common,kind="reported_actual",value=2.5,published_at=t(15),captured_at=t(15,1))
        m=evidence(issuer="MU",published_at=t(15,5),captured_at=t(15,5),decision_at=t(15,6),
                   before_at=t(14,59),after_at=t(15,5),benchmark_before_at=t(14,59),benchmark_after_at=t(15,5),
                   spot_before=100,spot_after=105,benchmark_before=500,benchmark_after=505)
        r=catalyst_discrepancy(e,a,m)
        self.assertEqual(r["scaled_surprise"],2)
        self.assertEqual(r["decision"],"PASS")
        self.assertIsNone(r["probability"])
        with self.assertRaises(ValueError):catalyst_discrepancy(dict(e,captured_at=t(15)),a,m)
        with self.assertRaises(ValueError):catalyst_discrepancy(dict(e,basis="GAAP"),a,m)
        with self.assertRaises(ValueError):catalyst_discrepancy(e,a,dict(m,benchmark_after_at=t(15,4)))
    def test_sweep(self):
        start=datetime(2026,12,16,14,30,tzinfo=timezone.utc)
        rows=[]
        for i in range(13):
            a=start+timedelta(minutes=i);b=a+timedelta(minutes=1)
            rows.append(dict(start_at=a.isoformat(),end_at=b.isoformat(),available_at=b.isoformat(),
                             open=100,high=101,low=99,close=100))
        rows[-1].update(low=98,close=99.5)
        at=(start+timedelta(minutes=13)).isoformat()
        self.assertEqual(structure(rows,at)["pattern"],"LOW_SWEEP_RECLAIM")
        with self.assertRaises(ValueError):structure(rows, (start+timedelta(minutes=12)).isoformat())
        rows[-1]["available_at"]=t(16)
        with self.assertRaises(ValueError):structure(rows,at)
    def test_capture_quarantine(self):
        row=normalize({"code":"US.NVDA261218P120000","Bid":[(3.7,1)],"Ask":[(3.55,2)]},t(15))
        self.assertIn("CROSSED_OR_LOCKED",row["flags"])
        self.assertIn("MISSING_SIDE_TIME",row["flags"])
        self.assertIsNone(row["exchange_quote_at"])
        self.assertFalse(row["execution_authorized"])
    def test_empty_and_missing_holdout(self):
        args=dict(holdout_start="2026-12-17T00:00:00+00:00",frozen_at=t(22))
        self.assertEqual(paired_direction([],**args)["status"],"INSUFFICIENT_OR_INCOMPLETE")
        x=dict(id="1",decision_at="2026-12-17T15:00:00+00:00",recorded_at="2026-12-17T15:00:01+00:00",
               target_at="2026-12-17T15:05:00+00:00",challenger=1,baseline=0,outcome=None)
        self.assertEqual(paired_direction([x],**args)["unresolved"],1)
        with self.assertRaises(ValueError):paired_direction([x,x],**args)
    def test_rsi_and_incomplete_benchmark(self):
        self.assertEqual(rsi_wilder(list(range(100,120))),100)
        self.assertEqual(rsi_wilder([100]*20),50)
        self.assertEqual(reversal_baseline([],t(15))["status"],"INSUFFICIENT_BARS")
    def test_missing_premium_reference(self):
        with self.assertRaises((ValueError,KeyError)):premium_residual({}, {}, t(15))

if __name__=="__main__":unittest.main()
