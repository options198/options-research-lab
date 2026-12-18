import hashlib,json,tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from noesis_workspace import report,journal_summary
from ameiva_chart_feed import read

class AmeivaReleaseTests(unittest.TestCase):
    def test_empty_founder_state(self):
        with tempfile.TemporaryDirectory() as root:
            r=report(root,datetime(2026,12,16,16,tzinfo=timezone.utc))
            self.assertEqual(r["brand"],"Astronaut Options Intelligence")
            self.assertIn("Options",r["modes"])
            self.assertIn("Research Journal",r["modes"])
            self.assertFalse(r["readiness"]["client_access"])
            self.assertFalse(r["live_authorized"])
    def test_after_hours_scanner_bar_is_not_fresh(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"ameiva_latest_scan.csv"
            path.write_text("Ticker,Sector,Price,Change_%,Bar_Time_CT,Status,Signal,VWAP_Est\n"
                            "NVDA,SEMIS,123.45,3.6,2026-12-16T15:54:00-06:00,RECENT_BAR,BULLISH_WATCH,122.0\n",
                            encoding="utf-8")
            at=datetime(2026,12,16,21,56,tzinfo=timezone.utc)
            r=report(root,at)
            self.assertEqual(r["market"]["status"],"AFTER_HOURS_OBSERVATIONS_ONLY")
            self.assertFalse(r["market"]["rows"][0]["fresh"])
            self.assertEqual(r["market"]["rows"][0]["session_class"],"AFTER_HOURS")
            self.assertEqual(r["market_session"]["state"],"AFTER_HOURS")
            self.assertEqual(r["decision"],"PASS")

    def test_journal_checks_hash(self):
        with tempfile.TemporaryDirectory() as root:
            folder=Path(root)/"noesis_decisions";folder.mkdir()
            raw=json.dumps({"symbol":"NVDA","decision":"PASS","live_authorized":False}).encode()
            (folder/(hashlib.sha256(raw).hexdigest()+".json")).write_bytes(raw)
            (folder/"invalid.json").write_bytes(raw)
            r=journal_summary(root)
            self.assertEqual((r["valid"],r["invalid"]),(1,1))
            self.assertFalse(r["outcomes_verified"])
    def test_independent_chart_feed_freshness(self):
        with tempfile.TemporaryDirectory() as root:
            at=datetime(2026,12,16,16,tzinfo=timezone.utc)
            p=Path(root)/"ameiva_latest_charts.json"
            for seconds,valid in [(30,True),(601,False),(-1,False)]:
                p.write_text(json.dumps({"captured_at":(at-timedelta(seconds=seconds)).isoformat(),"charts":{}}))
                self.assertEqual(read(root,at) is not None,valid)
if __name__=="__main__":unittest.main()
