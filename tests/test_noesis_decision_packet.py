import tempfile,unittest
from pathlib import Path
from noesis_decision_packet import build,digest,save_packet

class DecisionPacketTests(unittest.TestCase):
    def setUp(self):
        self.at="2026-12-16T16:00:00+00:00"
        contract_id="NVDA261218P00120000"
        self.bundle={"query":{"issuer":"NVDA","decision_at":self.at},"contracts":[dict(
            id=contract_id,symbol="NVDA",side="P",strike=120,ask=3.6,bid=3.5,
            expires_at="2026-12-18T21:00:00+00:00",quote_at=self.at,captured_at=self.at,
            source_id="synthetic-test",fingerprint="quote-fingerprint",multiplier=100,
            standard_deliverable=True,quote_verified=True,rights_cleared=True,
            bid_size=10,ask_size=12,iv=.7)]}
        self.row=dict(id=contract_id,side="P",strike=120,empirical_ev=30,empirical_return=30/363,
            full_premium_and_fees_at_risk=364,joint_stress_ev=10,joint_stress_return=.02,
            positive_weight=.6,p10_return=-.2,p50_return=.2,p90_return=.3,rejection_reasons=[],
            paths=[dict(weight=.6,pnl=100,stress_pnl=90,future_spot=115,future_iv=.7,event_id="a"),
                   dict(weight=.4,pnl=-75,stress_pnl=-85,future_spot=121,future_iv=.6,event_id="b")])
        self.report=dict(input_sha256=digest(self.bundle),symbol="NVDA",decision_at=self.at,event_id="synthetic",
            data_kind="SYNTHETIC",questions={},evidence={},blockers=["independent_validation_required"],
            engines={"empirical_contract":{"60":{"result":{"ranked":[self.row],"target_at":"2026-12-16T17:00:00+00:00"}}},
                     "historical_forecast":{"60":{"catalyst":{"result":{"status":"RESEARCH_DISTRIBUTION","matched_days":2}}}}})
    def test_dossier_math_and_no_authority(self):
        p=build(self.report,self.bundle);c=p["horizons"]["60"]["contracts"][0]
        self.assertAlmostEqual(c["modeled_net_ev"],30)
        self.assertAlmostEqual(c["expiry_breakeven"],116.4)
        self.assertAlmostEqual(c["quote"]["spread_cost_dollars"],10)
        self.assertTrue(c["passes_provisional_model_filters"])
        self.assertFalse(p["client_recommendation_authorized"])
        self.assertFalse(p["paper_fill_authorized"])
        self.assertEqual(p["decision"],"PASS")
    def test_cross_model_direction_and_missing(self):
        h=build(self.report,self.bundle)["horizons"]["60"]
        self.assertFalse(h["contracts"][0]["passes_cross_model_review"])
        self.assertEqual(h["status"],"NO_ELIGIBLE_CONTRACTS")
        for direction,expected in (("UP",False),("DOWN",True)):
            self.report["engines"]["model_disagreement"]={"60":{"status":"DIRECTIONALLY_ALIGNED","direction":direction}}
            h=build(self.report,self.bundle)["horizons"]["60"]
            self.assertEqual(h["contracts"][0]["passes_cross_model_review"],expected)
    def test_wrong_underlying_and_expiry(self):
        for field,value in (("symbol","AMD"),("expires_at","2026-12-16T16:30:00+00:00")):
            quote=self.bundle["contracts"][0]
            old=quote[field]
            quote[field]=value
            self.report["input_sha256"]=digest(self.bundle)
            self.assertEqual(build(self.report,self.bundle)["horizons"]["60"]["contracts"],[])
            quote[field]=old
    def test_input_tamper_rejected(self):
        self.bundle["contracts"][0]["ask"]=4
        with self.assertRaises(ValueError):build(self.report,self.bundle)
    def test_model_arithmetic_mismatch(self):
        self.row["empirical_ev"]=999
        h=build(self.report,self.bundle)["horizons"]["60"]
        self.assertEqual(h["contracts"],[])
        self.assertIn("reconciliation",h["rejected"][0]["reason"])
    def test_missing_quote_provenance_blocks_provisional_candidate(self):
        self.bundle["contracts"][0].pop("fingerprint")
        self.report["input_sha256"]=digest(self.bundle)
        p=build(self.report,self.bundle)
        c=p["horizons"]["60"]["contracts"][0]
        self.assertFalse(c["quote_metadata_valid"])
        self.assertFalse(c["passes_provisional_model_filters"])
        self.assertEqual(c["quote_integrity"]["status"],"MISSING_PROVENANCE")

    def test_model_rejection_retained(self):
        self.row["rejection_reasons"]=["premium_budget"]
        c=build(self.report,self.bundle)["horizons"]["60"]["contracts"][0]
        self.assertFalse(c["passes_provisional_model_filters"])
    def test_append_only_deduplication(self):
        with tempfile.TemporaryDirectory() as root:
            p=build(self.report,self.bundle)
            path=save_packet(root,p)
            self.assertEqual(path,save_packet(root,p))
            self.assertEqual(len(list(Path(root).rglob("*.json"))),1)
            path.write_text("tampered",encoding="utf-8")
            with self.assertRaises(ValueError):save_packet(root,p)
    def test_missing_scenarios_rejected(self):
        self.row["paths"]=[]
        self.assertEqual(build(self.report,self.bundle)["horizons"]["60"]["contracts"],[])
if __name__=="__main__":unittest.main()
