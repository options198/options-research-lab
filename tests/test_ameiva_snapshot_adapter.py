import csv
import json
import tempfile
import unittest
from pathlib import Path
from ameiva_snapshot_adapter import normalize, export

class SnapshotAdapterTests(unittest.TestCase):
    def fixture(self):
        return {"source":"alpaca_opra_requested","pages":[{
            "received_at":"2026-12-16T15:00:01Z",
            "payload":{"snapshots":{"NVDA261218C00120000":{"latestQuote":{
                "t":"2026-12-16T15:00:00Z","bp":2.0,"ap":2.1,"bs":4,"as":5}}}}}]}

    def test_preserves_provider_fields_without_attestation(self):
        rows, rejected = normalize(self.fixture())
        self.assertFalse(rejected)
        row = rows[0]
        self.assertEqual(row["contract_id"], "NVDA261218C00120000")
        self.assertEqual(row["quote_at"], "2026-12-16T15:00:00Z")
        self.assertEqual(row["bid_size"], 4)
        self.assertEqual(row["ask_size"], 5)
        self.assertFalse(row["rights_cleared"])
        self.assertFalse(row["quote_verified"])
        self.assertFalse(row["standard_deliverable"])
        self.assertIsNone(row["multiplier"])

    def test_missing_quote_timestamp_never_uses_capture_time(self):
        raw = self.fixture()
        del raw["pages"][0]["payload"]["snapshots"]["NVDA261218C00120000"]["latestQuote"]["t"]
        rows, _ = normalize(raw)
        self.assertIsNone(rows[0]["quote_at"])
        self.assertIsNotNone(rows[0]["captured_at"])

    def test_invalid_occ_date_rejected(self):
        raw = self.fixture()
        snapshots = raw["pages"][0]["payload"]["snapshots"]
        snapshots["NVDA261399C00120000"] = snapshots["NVDA261218C00120000"]
        rows, rejected = normalize(raw)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(rejected), 1)

    def test_incomplete_capture_fails(self):
        raw = self.fixture()
        raw["pages"][0]["payload"]["next_page_token"] = "more"
        with self.assertRaises(ValueError):
            normalize(raw)

    def test_export_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)/"raw.json"
            output = Path(directory)/"ameiva_contracts_test.csv"
            source.write_text(json.dumps(self.fixture()))
            export(source, output)
            with output.open(newline="") as handle:
                self.assertEqual(len(list(csv.DictReader(handle))), 1)
            with self.assertRaises(FileExistsError):
                export(source, output)

if __name__ == "__main__":
    unittest.main()
