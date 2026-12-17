import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from noesis_workspace import read_evidence_bundle

class BundleReaderTests(unittest.TestCase):
    def test_missing(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            bundle,status=read_evidence_bundle(directory)
            self.assertIsNone(bundle)
            self.assertEqual(status["status"],"MISSING")

    def test_invalid_primary_never_silently_uses_legacy(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            root=Path(directory)
            (root/"ameiva_evidence_bundle.json").write_text("{broken")
            (root/"noesis_evidence_bundle.json").write_text(json.dumps({"query":{}}))
            bundle,status=read_evidence_bundle(root)
            self.assertIsNone(bundle)
            self.assertEqual(status["file"],"ameiva_evidence_bundle.json")

    def test_explicit_missing_path_does_not_fall_back(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/"ameiva_evidence_bundle.json").write_text(json.dumps({"query":{}}))
            with patch.dict(os.environ, {"AMEIVA_EVIDENCE_BUNDLE":str(root/"missing.json")}):
                bundle,status=read_evidence_bundle(root)
            self.assertIsNone(bundle)
            self.assertEqual(status["status"],"MISSING")

    def test_parsed_is_not_verified(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            root=Path(directory)
            (root/"ameiva_evidence_bundle.json").write_text(json.dumps({"query":{}}))
            bundle,status=read_evidence_bundle(root)
            self.assertEqual(bundle,{"query":{}})
            self.assertEqual(status["status"],"PARSED_UNVERIFIED")
