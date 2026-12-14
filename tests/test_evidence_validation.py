import unittest, sqlite3, json
from pathlib import Path
from copy import deepcopy
from earnings_ledger import ingest,read,guidance_comparisons
from guidance_revisions import latest_guidance
from validation_diagnostics import regime,decay_curve,calibration_fit,calibrated_probability,portfolio_exposure,paired_benchmark
from quote_stream_replay import replay_stream
from test_quote_replay import ReplayTests

ROOT=Path(__file__).resolve().parents[1]
class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.rows=json.loads((ROOT/"research/mu_earnings_seed.json").read_text())
        self.db=sqlite3.connect(":memory:")
    def tearDown(self):self.db.close()
    def test_roundtrip(self):
        ingest(self.db,self.rows);ingest(self.db,self.rows)
        self.assertEqual(len(read(self.db)),5)
    def test_conflict(self):
        ingest(self.db,self.rows);r=dict(self.rows[0],gaap_eps=99)
        with self.assertRaises(ValueError):ingest(self.db,[r])
    def test_no_update(self):
        ingest(self.db,self.rows)
        with self.assertRaises(sqlite3.DatabaseError):self.db.execute("UPDATE earnings_fact SET sha256='bad'")
    def test_no_promotion(self):
        with self.assertRaises(ValueError):ingest(self.db,[dict(self.rows[0],market_training_eligible=True)])
    def test_revised_guidance(self):
        rev=json.loads((ROOT/"research/mu_guidance_revisions.json").read_text())
        result=latest_guidance(self.rows[3],rev)
        self.assertAlmostEqual(result["difference"],.18)
        self.assertFalse(result["market_training_eligible"])
        self.assertFalse(result["completeness_verified"])
    def test_same_day_revision_excluded(self):
        r=dict(issuer="MU",period="2025Q4",release_date="2025-09-23",kind="issuer_guidance_midpoint",adjusted_eps=3,revenue_millions=11000,source_url="fixture")
        self.assertIsNone(latest_guidance(self.rows[3],[r]))

class DiagnosticsTests(unittest.TestCase):
    def test_regime(self):
        self.assertEqual(regime(return20=.04,realized_vol=.3,prior_vol_median=.2),("NORMAL_VOL","UP") if .3/.2<1.5 else ("HIGH_VOL","UP"))
    def test_decay_common(self):
        base=dict(event_id="q",symbol="XYZ",decision_at="2025-01-01T00:00:00Z",mode="catalyst",status="RESEARCH_DISTRIBUTION")
        a=dict(base,horizon_minutes=60,paths=[dict(event_id=str(i),log_return=.01) for i in range(40)])
        b=dict(base,horizon_minutes=1440,paths=[dict(event_id=str(i),log_return=.02) for i in range(5,45)])
        r=decay_curve([a,b]);self.assertEqual(r["common"],35);self.assertAlmostEqual(r["curve"][1]["mean_log_return"],.02)
    def test_decay_abstains(self):
        a=dict(event_id="q",symbol="XYZ",decision_at="2025-01-01T00:00:00Z",mode="catalyst",status="RESEARCH_DISTRIBUTION",horizon_minutes=60,paths=[])
        self.assertEqual(decay_curve([a])["status"],"PASS")
    def calibration(self):
        return [dict(id=str(i),decision_at="2025-01-01T00:00:00Z",target_at="2025-01-02T00:00:00Z",label_available_at="2025-01-02T00:01:00Z",verified=True,p=.7,y=i<10) for i in range(20)]
    def test_calibration(self):
        m=calibration_fit(self.calibration(),cutoff="2025-01-05T00:00:00Z")
        self.assertAlmostEqual(calibrated_probability(m,.7,decision_at="2025-01-06T00:00:00Z",event_id="new"),.5)
        self.assertIsNone(calibrated_probability(m,.1,decision_at="2025-01-06T00:00:00Z",event_id="new"))
    def test_calibration_fit_id(self):
        m=calibration_fit(self.calibration(),cutoff="2025-01-05T00:00:00Z")
        with self.assertRaises(ValueError):calibrated_probability(m,.7,decision_at="2025-01-06T00:00:00Z",event_id="0")
    def test_calibration_embargo(self):
        m=calibration_fit(self.calibration(),cutoff="2025-01-02T12:00:00Z")
        self.assertEqual(sum(m["counts"]),0)
    def test_portfolio(self):
        p=dict(id="a",issuer="MU",sector="semiconductor",long_only=True,quantity=2,stress_full_risk=200)
        r=portfolio_exposure([p,dict(p,id="b",issuer="AMD")],account_equity=5000)
        self.assertEqual(r["gross_premium_risk"],800);self.assertEqual(r["sector_risk"]["semiconductor"],800)
    def test_paired(self):
        rows=[dict(id=str(i),cluster=str(i),candidate=2,baseline=1) for i in range(20)]
        r=paired_benchmark(rows,expected_ids=[x["id"] for x in rows],draws=100)
        self.assertEqual(r["ci95"],[1,1]);self.assertFalse(r["promotion_authorized"])
    def test_missing_paired(self):
        r=paired_benchmark([dict(id="1",candidate=None,baseline=0)],expected_ids=["1"])
        self.assertEqual(r["status"],"INCOMPLETE")

class StreamTests(unittest.TestCase):
    def setUp(self):
        f=ReplayTests();f.setUp()
        self.clock,self.slot,self.a,self.b=f.clock,f.slot,f.a,f.b
        self.manifest=dict(contract_id="XYZC",symbol="XYZ",complete=True,rights_cleared=True,source_id="fixture",fingerprint="fixture",start_at="2026-11-27T16:00:00Z",end_at="2026-11-27T17:00:30Z")
    def run_stream(self,quotes):
        return replay_stream(self.slot,quotes,self.manifest,observed_by="2026-11-27T17:01:00Z",clock=self.clock)
    def test_first_not_best(self):
        late=dict(self.a,quote_at="2026-11-27T16:00:04Z",available_at="2026-11-27T16:00:05Z",ask=1.8,bid=1.7)
        self.assertAlmostEqual(self.run_stream([late,self.b,self.a])["pnl"],94.7)
    def test_invalid_first(self):
        bad=dict(self.a,verified=False)
        late=dict(self.a,quote_at="2026-11-27T16:00:04Z",available_at="2026-11-27T16:00:05Z")
        self.assertEqual(self.run_stream([bad,late,self.b])["status"],"UNRESOLVED_ENTRY")
    def test_incomplete(self):
        self.manifest["complete"]=False
        self.assertEqual(self.run_stream([self.a,self.b])["status"],"UNRESOLVED_ENTRY")
    def test_close(self):
        self.slot["horizon_minutes"]=120
        self.assertEqual(self.run_stream([self.a,self.b])["reason"],"close_endpoint_requires_predeclared_exit_rule")
    def test_equal_time(self):
        with self.assertRaises(ValueError):self.run_stream([self.a,self.a,self.b])
