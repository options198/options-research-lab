import unittest,tempfile,csv,threading
from pathlib import Path
from datetime import datetime,timezone,timedelta
from ameiva_managed_scanner import row,FIELDS
from ameiva_supervisor import Supervisor,persist_alerts,alert_history
from noesis_workspace import local_market

AT=datetime(2026,12,16,14,48,tzinfo=timezone.utc)
class SupervisorTests(unittest.TestCase):
    def test_true_gap_and_intraday(self):
        prev=datetime(2026,12,15,20,59,tzinfo=timezone.utc)
        opened=datetime(2026,12,16,14,30,tzinfo=timezone.utc)
        bars={prev:(100,100,100,100,1)}
        for i in range(18):
            p=102+i/10
            bars[opened+timedelta(minutes=i)]=(p,p+.1,p-.1,p,100)
        r=row("CRWV",bars,AT)
        self.assertAlmostEqual(r["Gap_%"],2)
        self.assertAlmostEqual(r["Intraday_%"],100*(103.7/102-1))
        self.assertAlmostEqual((1+r["Gap_%"]/100)*(1+r["Intraday_%"]/100),1+r["Change_%"]/100)
        self.assertIsNotNone(r["VWAP_Est"])
        bars.pop(opened+timedelta(minutes=5))
        self.assertIsNone(row("CRWV",bars,AT)["VWAP_Est"])
        bars.pop(prev)
        self.assertIsNone(row("CRWV",bars,AT))
    def test_managed_fallback_preserves_external_file(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name,t in (("ameiva_latest_scan.csv",AT-timedelta(minutes=10)),("ameiva_managed_scan.csv",AT-timedelta(minutes=1))):
                with (root/name).open("w",newline="") as f:
                    w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerow(dict(Ticker="CRWV",Sector="AI_INFRA",Price=100,**{"Change_%":2},Bar_Time_CT=t.isoformat(),Signal="PASS"))
            self.assertEqual(local_market(root,AT)["scanner_path"],"ameiva_managed_scan.csv")
            self.assertTrue((root/"ameiva_latest_scan.csv").is_file())
    def test_journal_is_idempotent_and_expired_is_not_current(self):
        a=dict(status="EXAMINE_RESEARCH_ONLY",decision="PASS",execution_authorized=False,quote_at=AT.isoformat(),valid_until=(AT+timedelta(seconds=5)).isoformat())
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(persist_alerts(d,[a],AT),1)
            self.assertEqual(persist_alerts(d,[a],AT),0)
            self.assertEqual(persist_alerts(d,[a],AT+timedelta(seconds=6)),0)
            self.assertEqual(alert_history(d,AT+timedelta(seconds=6))[0]["display_status"],"HISTORICAL_RECEIPT_NOT_AN_ALERT")
            p=next((Path(d)/"ameiva_alert_journal").glob("*.json"));p.write_text("{}")
            self.assertEqual(alert_history(d,AT),[])
    def test_supervisor_stops_and_rejects_duplicate(self):
        stop=threading.Event();s=Supervisor(".",stop)
        def cycle():stop.set();return {"status":"FIXTURE"}
        s.start("fixture",cycle,1)
        s.threads["fixture"].join(3)
        self.assertEqual(s.status()["fixture"]["state"],"STOPPED")
        self.assertEqual(s.status()["fixture"]["result"]["status"],"FIXTURE")
        with self.assertRaises(ValueError):s.start("fixture",cycle,1)

if __name__=="__main__":unittest.main()
