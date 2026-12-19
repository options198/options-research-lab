import json
from datetime import datetime,timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from astronaut_autonomous import matches,restart_delay,supervise,singleton
from astronaut_treasury_r30 import parse,cycle
from astronaut_data_readiness_r30 import build
from ameiva_build import DESK_REVISION

AT=datetime(2026,12,18,22,tzinfo=timezone.utc)
def xml(day="2026-12-18",ten="4.25"):
    return (f'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:m="http://schemas.microsoft.com/ado/2007/08/dataservices/metadata" xmlns:d="http://schemas.microsoft.com/ado/2007/08/dataservices"><entry><content><m:properties><d:NEW_DATE>{day}T00:00:00</d:NEW_DATE><d:BC_2YEAR>3.9</d:BC_2YEAR><d:BC_5YEAR>4.0</d:BC_5YEAR><d:BC_10YEAR>{ten}</d:BC_10YEAR><d:BC_30YEAR>4.7</d:BC_30YEAR></m:properties></content></entry></feed>').encode()

class TreasuryTests(unittest.TestCase):
    def test_receipt_and_distinct_timestamps(self):
        with tempfile.TemporaryDirectory() as root:
            result=cycle(root,transport=lambda _:xml(),clock=lambda:AT)
            self.assertEqual(result["status"],"OFFICIAL_DAILY_OBSERVED")
            self.assertEqual(result["latest"]["yield_percent"]["10y"],4.25)
            self.assertEqual(result["latest"]["effective_date"],"2026-12-18")
            self.assertIsNone(result["published_at"])
            self.assertEqual(result["known_at"],AT.isoformat())
            self.assertFalse(result["intraday"])
            file=Path(root)/"astronaut_treasury_receipts"/(result["receipt_id"]+".json")
            self.assertEqual(json.loads(file.read_bytes())["raw_sha256"],result["raw_sha256"])
    def test_future_invalid_and_malformed_rejected(self):
        for raw in (xml("2026-12-19"),xml(ten="nan"),b"<html/>",b"<!DOCTYPE a><feed/>",xml("2026-11-18")):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    parse(raw,AT,"202612")
    def test_no_values_when_transport_fails(self):
        with tempfile.TemporaryDirectory() as root:
            def failed(_):raise OSError("offline")
            with self.assertRaises(OSError):cycle(root,transport=failed,clock=lambda:AT)
            self.assertFalse((Path(root)/"astronaut_treasury_receipts").exists())

class ReadinessTests(unittest.TestCase):
    def test_old_and_failed_worker_not_promoted(self):
        market={"coverage":{"core_recent":["SPY"]},"synchronized_breadth":{"observed":1}}
        good={"status":"OFFICIAL_DAILY_OBSERVED","intraday":False,"received_at":AT.isoformat(),"latest":{"effective_date":"2026-12-18"}}
        jobs={"treasury_daily":{"state":"WAITING","last_success":AT.isoformat(),"result":good}}
        r=build(AT,market,jobs,"CLOSED")
        self.assertEqual(len(r["components"]),11);self.assertEqual(r["decision"],"PASS")
        self.assertFalse(r["execution_authorized"])
        self.assertEqual(r["components"][4]["status"],"OFFICIAL_DAILY_OBSERVED")
        jobs["treasury_daily"]["state"]="BACKOFF"
        self.assertIn("STALE",build(AT,market,jobs,"CLOSED")["components"][4]["status"])
    def test_no_live_confirmation_from_configuration(self):
        r=build(AT,{},{},"REGULAR",rights=True,local_model=True)
        self.assertIn("UNVERIFIED",r["components"][6]["status"])
        self.assertEqual(r["overall"],"PARTIAL")

class Child:
    def __init__(self,pid):self.pid=pid;self.dead=False;self.terminated=0
    def poll(self):return 1 if self.dead else None
    def terminate(self):self.dead=True;self.terminated+=1
    def wait(self,timeout=None):return 1

class WatchdogTests(unittest.TestCase):
    def test_identity_required(self):
        p=dict(service="ameiva-terminal",desk_revision=DESK_REVISION,process_id=21,research_only=True,execution_authorized=False)
        self.assertTrue(matches(p,21));self.assertFalse(matches(p,20))
        self.assertFalse(matches(dict(p,execution_authorized=True),21))
        self.assertEqual(restart_delay(1),5);self.assertEqual(restart_delay(500),300)
    def test_unresponsive_child_restarted_without_killing_others(self):
        children=[];records=[];t=[0];calls=[0]
        def popen(*args,**kwargs):
            c=Child(100+len(children));children.append(c);calls[0]=0;return c
        def probe(port):
            calls[0]+=1
            if calls[0]==1:
                return dict(service="ameiva-terminal",desk_revision=DESK_REVISION,process_id=children[-1].pid,research_only=True,execution_authorized=False)
            return {}
        def sleep(i):t[0]+=i
        with tempfile.TemporaryDirectory() as root:
            result=supervise(root,root,popen=popen,probe_fn=probe,occupied=lambda:False,select=lambda:8766,
                status=lambda root,**kw:records.append(kw),clock=lambda:t[0],sleep=sleep,max_cycles=2)
        self.assertEqual(result,1);self.assertEqual(len(children),2)
        self.assertTrue(all(c.terminated==1 for c in children))
        self.assertEqual(sum(r["state"]=="RUNNING" for r in records),2)
        self.assertEqual(sum(r["state"]=="DEGRADED_HEARTBEAT" for r in records),6)
        self.assertEqual(records[-1]["retry_seconds"],10)
    def test_existing_terminal_is_not_replaced(self):
        with tempfile.TemporaryDirectory() as root:
            with patch("astronaut_autonomous.subprocess.Popen") as spawn:
                result=supervise(root,root,occupied=lambda:True,max_cycles=1)
                spawn.assert_not_called()
            self.assertEqual(result,2)
            self.assertEqual(json.loads((Path(root)/"astronaut_autonomous_status.json").read_text())["state"],"BLOCKED_EXISTING_TERMINAL")
    def test_stop_marker_does_not_spawn(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root)/"astronaut_autonomous.stop").touch()
            self.assertEqual(supervise(root,root,max_cycles=1),0)
            self.assertEqual(json.loads((Path(root)/"astronaut_autonomous_status.json").read_text())["state"],"STOPPED_BY_REQUEST")
    def test_lock_released_after_exit(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"lock"
            with singleton(path):
                with self.assertRaises(OSError):
                    with singleton(path):pass
            with singleton(path):pass

if __name__=="__main__": unittest.main()
