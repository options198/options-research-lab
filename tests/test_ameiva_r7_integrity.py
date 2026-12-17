"""R7 regression fixtures: synthetic only, no evidence or performance claim."""
import unittest
from datetime import date,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from ameiva_calibration_r4 import row_times,fit,evaluate
from test_ameiva_adaptive_r4 import forecast_row,IDENTITY
from test_ameiva_evidence_assembly import AssemblyTests
from ameiva_evidence_assembly import assemble

class R7(unittest.TestCase):
    def test_wrong_target_rejected(self):
        r=forecast_row(date(2026,12,16),"bad")
        r["target_at"]=r["decision_at"]
        with self.assertRaises(ValueError):row_times(r)
        r=forecast_row(date(2026,12,16),"bad")
        r["horizon_minutes"]=390
        with self.assertRaisesRegex(ValueError,"trading-minute"):row_times(r)
    def test_future_freeze_rejected_even_without_outcome(self):
        model=fit([],cutoff="2026-12-01T00:00:00Z",model_identity=IDENTITY)
        r=forecast_row(date(2026,12,16),"future")
        r["outcome"]=None
        with self.assertRaisesRegex(ValueError,"evaluation cutoff"):
            evaluate(model,[r],expected_ids=["future"],observed_by="2026-12-15T00:00:00Z")
    def test_new_manifest_inputs_hash_pinned(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            helper=AssemblyTests()
            path,manifest,_=helper.fixture(root)
            helper.write_component(root,manifest,"stock_intelligence",{"fundamentals":{}})
            helper.write_component(root,manifest,"variance_decision_at","2026-12-16T14:00:00Z")
            path.write_text(json.dumps(manifest))
            bundle=assemble(path)
            self.assertEqual(bundle["stock_intelligence"],{"fundamentals":{}})
            self.assertIn("variance_decision_at",bundle["assembly"]["component_sha256"])
            helper.write_component(root,manifest,"variance_decision_at","2026-12-16T16:00:00Z")
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError,"future variance"):assemble(path)
