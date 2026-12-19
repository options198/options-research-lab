import hashlib,json,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone
from ameiva_alert_history_r22 import final_two_hours,window

AT=datetime(2026,12,17,22,tzinfo=timezone.utc)
class AlertReviewTests(unittest.TestCase):
    def save(self,folder,quote,until,**fields):
        a=dict(status="EXAMINE_RESEARCH_ONLY",decision="PASS",execution_authorized=False,
               quote_at=quote,valid_until=until,**fields)
        raw=json.dumps(a).encode()
        (folder/(hashlib.sha256(raw).hexdigest()+".json")).write_bytes(raw)
    def test_missing_and_empty_journal(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(final_two_hours(d,AT)["status"],"JOURNAL_MISSING")
            (Path(d)/"ameiva_alert_journal").mkdir()
            r=final_two_hours(d,AT)
            self.assertEqual(r["status"],"NO_MATCHING_SAVED_RECEIPTS")
            self.assertFalse(r["complete_alert_capture_verified"])
            self.assertEqual(r["start_at"],"2026-12-17T19:00:00+00:00")
            self.assertEqual(r["end_at"],"2026-12-17T21:00:00+00:00")
    def test_full_window_and_pagination(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"ameiva_alert_journal";f.mkdir()
            for i in range(40):
                self.save(f,f"2026-12-17T19:{i:02}:00Z",f"2026-12-17T19:{i:02}:05Z",contract_id=str(i))
            self.save(f,"2026-12-17T18:00:00Z","2026-12-17T18:00:05Z")
            (f/"invalid.json").write_text("{}")
            r=final_two_hours(d,AT,limit=30)
            self.assertEqual(r["matching_receipts"],40)
            self.assertEqual(r["invalid_files"],1)
            self.assertEqual(r["next_offset"],30)
            self.assertEqual(len(final_two_hours(d,AT,limit=30,offset=30)["rows"]),10)
            self.assertEqual(r["rows"][0]["time_basis"],"QUOTE_VALIDITY_OVERLAP_ONLY")
    def test_early_close_and_future_session(self):
        with tempfile.TemporaryDirectory() as d:
            r=final_two_hours(d,AT,"2026-11-27")
            self.assertEqual(r["start_at"],"2026-11-27T16:00:00+00:00")
            self.assertEqual(r["end_at"],"2026-11-27T18:00:00+00:00")
            with self.assertRaises(ValueError):final_two_hours(d,AT,"2026-12-18")
if __name__=="__main__":unittest.main()
