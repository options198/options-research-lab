import unittest
from datetime import datetime,date,timedelta,timezone
from unittest.mock import patch
from ameiva_calibration_r4 import fit,apply,evaluate
from ameiva_structure_risk_r4 import retest,portfolio_scenarios
from ameiva_policy_r3 import exit_policy
from ameiva_integrity import session_bounds

IDENTITY=("model-A","XNYS_REGULAR_TRADING_MINUTES_V1",60,"positive_log_return")

def forecast_row(d,i,p=.7,up=True):
    opened,_=session_bounds(d)
    at=opened+timedelta(minutes=10)
    target=at+timedelta(hours=1)
    return dict(id=str(i),model_id=IDENTITY[0],horizon_basis=IDENTITY[1],horizon_minutes=60,
                target_definition=IDENTITY[3],decision_at=at.isoformat(),frozen_at=at.isoformat(),
                target_at=target.isoformat(),p=p,data_kind="PROSPECTIVE_RESEARCH",
                forecast_fingerprint="synthetic-fixture",
                outcome=dict(up=up,observed_at=target.isoformat(),available_at=target.isoformat(),
                             source_id="fixture",fingerprint="synthetic-label",verified=True))

class R4(unittest.TestCase):
    def test_calibration_distinct_days_and_matched_cohort(self):
        days=[date(2026,10,1)+timedelta(days=i) for i in range(40)]
        days=[d for d in days if session_bounds(d) is not None][:20]
        train=[forecast_row(d,i,up=i<15) for i,d in enumerate(days)]
        model=fit(train,cutoff="2026-12-01T00:00:00+00:00",model_identity=IDENTITY)
        self.assertAlmostEqual(model["rates"][3],16/22)
        test=forecast_row(date(2026,12,16),"test")
        self.assertAlmostEqual(apply(model,test),16/22)
        self.assertIsNone(apply(model,dict(test,p=.1)))
        with self.assertRaises(ValueError):apply(model,train[0])
        with self.assertRaises(ValueError):apply(dict(model,rates=[1]*5),test)
        with self.assertRaises(ValueError):evaluate(model,[test],expected_ids=["test","missing"],observed_by="2026-12-17T00:00:00+00:00")
        r=evaluate(model,[dict(test,outcome=None)],expected_ids=["test"],observed_by="2026-12-17T00:00:00+00:00")
        self.assertEqual(r["missing"],1)
        self.assertFalse(r["independent_validation"])
    def test_same_day_not_twenty_samples(self):
        train=[forecast_row(date(2026,10,1),i) for i in range(100)]
        m=fit(train,cutoff="2026-12-01T00:00:00+00:00",model_identity=IDENTITY)
        self.assertEqual(m["days_per_bin"][3],1)
        self.assertIsNone(m["rates"][3])
    def test_retest_is_separate_and_current(self):
        opened,_=session_bounds(date(2026,12,16))
        rows=[]
        for i in range(15):
            a=opened+timedelta(minutes=i);z=a+timedelta(minutes=1)
            rows.append(dict(start_at=a.isoformat(),end_at=z.isoformat(),available_at=z.isoformat(),
                             open=100,high=101,low=99,close=100))
        rows[12].update(low=98,close=99.5)
        rows[13].update(open=99.5,low=99,high=100,close=99.8)
        rows[14].update(open=99.8,high=101,low=99.7,close=100.5)
        at=rows[-1]["end_at"]
        self.assertEqual(retest(rows,at)["status"],"CONFIRMED_RETEST_RESEARCH")
        self.assertEqual(retest(rows[:-1],rows[-2]["end_at"])["status"],"NO_CONFIRMED_RETEST")
        rows[-1]["available_at"]=(opened+timedelta(minutes=20)).isoformat()
        with self.assertRaises(ValueError):retest(rows,at)
    def test_sector_concentration_and_joint_stress(self):
        positions=[dict(id=k,issuer=k,sector="SEMIS",quantity=1,long_only=True,full_risk_per_contract=100) for k in ("A","B")]
        caps=dict(gross_fraction=.3,issuer_fraction=.15,sector_fraction=.15,scenario_loss_fraction=.1)
        r=portfolio_scenarios(positions,[dict(name="joint selloff",pnl_by_position={"A":-80,"B":-80})],
                              research_equity=1000,limits=caps)
        self.assertEqual(r["worst_scenario_loss"],160)
        self.assertEqual(set(r["breached"]),{"sector_fraction","scenario_loss_fraction"})
        with self.assertRaises(ValueError):portfolio_scenarios(positions,[dict(name="missing",pnl_by_position={"A":0})],research_equity=1000,limits=caps)
    def test_exit_cannot_trigger_before_entry_available(self):
        from session_clock import EquitySessionClock
        clock=EquitySessionClock()
        at=datetime(2026,12,16,15,tzinfo=timezone.utc)
        def q(t,a,bid):
            return dict(quote_at=(at+timedelta(seconds=t)).isoformat(),available_at=(at+timedelta(seconds=a)).isoformat(),
                        verified=True,rights_cleared=True,source_id="fixture",fingerprint="synthetic",
                        multiplier=100,standard_deliverable=True,bid=bid,ask=bid+.05,bid_size=10,ask_size=10)
        quotes=[q(1,3,1),q(2,2,2),q(4,4,1),q(60,60,1)]
        fixed=dict(status="QUOTE_PROXY",entry_at=quotes[0]["quote_at"],exit_at=quotes[-1]["quote_at"],
                   entry_cost=105,pnl=-5,net_return=-5/105)
        with patch("quote_stream_replay.replay_stream",return_value=fixed):
            r=exit_policy({"id":"fixture"},iter(quotes),{},observed_by=(at+timedelta(minutes=2)).isoformat(),clock=clock)
        self.assertEqual(r["trigger"],"TIME_EXIT")
        self.assertEqual(r["pnl"],-5)

    def test_learning_error_flags(self):
        from ameiva_learning_r4 import review
        r=forecast_row(date(2026,12,16),"failure",up=False)
        r.update(q10=-.01,q50=.01,q90=.03,predicted_iv_change=.02)
        r["outcome"].update(log_return=-.05,iv_change=-.01)
        out=review([r],expected_ids=["failure"],observed_by="2026-12-17T00:00:00+00:00")
        self.assertEqual(set(out["cases"][0]["tags"]),{"DIRECTION_MISS","BELOW_PREDICTED_INTERVAL","IV_DIRECTION_MISS"})
        self.assertFalse(out["automatic_retraining_authorized"])

if __name__=="__main__":unittest.main()
