import hashlib
import json
import os
from unittest.mock import patch
import tempfile
import unittest
from pathlib import Path
from ameiva_evidence_assembly import assemble
from event_forecast import FEATURES

class AssemblyTests(unittest.TestCase):
    def fixture(self,root):
        at="2026-12-16T15:00:00Z"
        published="2026-12-16T14:45:00Z"
        before="2026-12-16T14:30:00Z"
        feature={"source_id":"fixture","fingerprint":"fixture","asof":before,"available_at":before,"value":0.1}
        item={"source_id":"fixture","fingerprint":"fixture","summary":"Synthetic test",
              "public":True,"rights_cleared":True,"asof":before,"available_at":before}
        query={"id":"test","issuer":"NVDA","kind":"earnings","source_id":"fixture","fingerprint":"fixture",
               "public":True,"rights_cleared":True,"published_at":published,"captured_at":published,
               "decision_at":at,"horizon_basis":"XNYS_REGULAR_TRADING_MINUTES_V1",
               "features":{key:dict(feature) for key in FEATURES}}
        components={"query":query,"catalyst":{key:dict(item) for key in ("event","expectations","outlook","priced_in")},
                    "evidence":{},"history":[],"market":{"symbol":"NVDA"},"contracts":[]}
        manifest={"schema":"AMEIVA_EVIDENCE_MANIFEST_R1","data_kind":"SYNTHETIC","components":{}}
        for name,data in components.items():
            self.write_component(root,manifest,name,data)
        path=root/"manifest.json"
        path.write_text(json.dumps(manifest))
        return path,manifest,components
    def write_component(self,root,manifest,name,data):
        raw=json.dumps(data).encode()
        path=root/(name+".json")
        path.write_bytes(raw)
        manifest["components"][name]={"file":path.name,"sha256":hashlib.sha256(raw).hexdigest()}
    def test_assembly_preserves_timestamps_and_empty_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            path,manifest,components=self.fixture(Path(directory))
            bundle=assemble(path)
            self.assertEqual(bundle["query"],components["query"])
            self.assertEqual(bundle["history"],[])
            self.assertFalse(bundle["assembly"]["independent_authentication"])
            self.assertEqual(bundle["data_kind"],"SYNTHETIC")
    def test_gateway_reads_assembled_bundle(self):
        from noesis_workspace import read_evidence_bundle
        with tempfile.TemporaryDirectory() as directory:
            path,_,_=self.fixture(Path(directory))
            with patch.dict(os.environ, {"AMEIVA_EVIDENCE_MANIFEST":str(path)},clear=True):
                bundle,status=read_evidence_bundle(directory)
            self.assertEqual(status["status"],"ASSEMBLED_UNVERIFIED")
            self.assertEqual(bundle["query"]["issuer"],"NVDA")

    def test_modified_component_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);path,_,_=self.fixture(root)
            (root/"history.json").write_text("[1]")
            with self.assertRaisesRegex(ValueError,"hash mismatch"):assemble(path)
    def test_future_expectation_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);path,manifest,components=self.fixture(root)
            components["catalyst"]["expectations"]["available_at"]="2026-12-16T14:50:00Z"
            self.write_component(root,manifest,"catalyst",components["catalyst"])
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError,"expectations"):assemble(path)
    def test_missing_component_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path,manifest,_=self.fixture(Path(directory))
            del manifest["components"]["history"]
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError,"missing components"):assemble(path)
    def test_path_escape_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path,manifest,_=self.fixture(Path(directory))
            manifest["components"]["history"]["file"]="../history.json"
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError,"outside"):assemble(path)

    def test_hash_pinned_ambiguous_json_rejected(self):
        for raw in (b'{"symbol":"WRONG","symbol":"NVDA"}',
                    b'{"symbol":"NVDA","value":NaN}',
                    b'{"symbol":"NVDA","value":Infinity}',
                    b'{"symbol":"NVDA","value":1e999}',
                    b'{"symbol":"NVDA","nested":{"a":1,"a":2}}'):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as directory:
                root=Path(directory);path,manifest,_=self.fixture(root)
                (root/"market.json").write_bytes(raw)
                manifest["components"]["market"]["sha256"]=hashlib.sha256(raw).hexdigest()
                path.write_text(json.dumps(manifest))
                with self.assertRaisesRegex(ValueError,"duplicate JSON key|nonfinite JSON"):
                    assemble(path)

    def test_duplicate_manifest_key_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path,_,_=self.fixture(Path(directory))
            raw=path.read_text()
            path.write_text(raw[:-1]+',"data_kind":"PROSPECTIVE_RESEARCH"}')
            with self.assertRaisesRegex(ValueError,"duplicate JSON key"):
                assemble(path)
