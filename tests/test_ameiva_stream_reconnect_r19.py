"""Synthetic stream ledger replay; no network, credentials or executable quotes."""
import tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from unittest.mock import patch
from noesis_stream import Ledger
from ameiva_stream_status import read

AT=datetime(2026,12,17,19,0,tzinfo=timezone.utc)
CID="CRWV261218C00047000"

class ReconnectTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"noesis_stream.sqlite3"
        self.env=patch.dict("os.environ",{"NOESIS_LEDGER":str(self.path)})
        self.env.start()
        self.ledger=Ledger(self.path,legacy_signals=False)
    def tearDown(self):
        self.ledger.db.close()
        self.env.stop()
        self.tmp.cleanup()
    def quote(self,exchange,received,symbol=CID,feed="opra"):
        self.ledger.record(feed,{"T":"q","S":symbol,"t":exchange.isoformat(),
            "bp":4.0,"ap":4.1,"bs":10,"as":10},received)
    def view(self,at=AT):
        r=read(self.tmp.name,at)
        self.assertFalse(r["execution_authorized"])
        self.assertEqual(r["decision"],"PASS")
        return r
    def test_reconnect_replayed_exchange_time(self):
        self.ledger.health("opra","subscribed",AT-timedelta(seconds=4))
        self.ledger.health("opra","disconnected",AT-timedelta(seconds=3))
        self.ledger.health("opra","subscribed",AT-timedelta(seconds=2))
        self.quote(AT-timedelta(seconds=3),AT-timedelta(seconds=1))
        self.assertFalse(self.view()["quotes"][0]["recent"])
        self.quote(AT-timedelta(seconds=1),AT)
        self.assertTrue(self.view()["quotes"][0]["recent"])
        self.ledger.health("opra","disconnected",AT)
        self.assertFalse(self.view()["quotes"][0]["recent"])
    def test_health_without_post_subscription_event(self):
        self.quote(AT-timedelta(seconds=3),AT-timedelta(seconds=3))
        self.ledger.health("opra","subscribed",AT-timedelta(seconds=1))
        self.assertFalse(self.view()["feeds"][0]["recent_activity"])
    def test_payload_mismatch_and_expired_contract(self):
        self.ledger.health("opra","subscribed",AT-timedelta(seconds=3))
        self.quote(AT,AT)
        self.quote(AT,AT,"CRWV261216C00047000")
        with self.ledger.db:
            self.ledger.db.execute("UPDATE events SET symbol=? WHERE symbol=?",("NVDA261218C00047000",CID))
        self.assertEqual(self.view()["quotes"],[])
    def test_indicative_never_authenticated(self):
        self.ledger.health("indicative","subscribed",AT-timedelta(seconds=2))
        self.quote(AT,AT,feed="indicative")
        q=self.view()["quotes"][0]
        self.assertEqual(q["status"],"INDICATIVE_NOT_EXECUTABLE")
        self.assertFalse(q["independently_verified"])
    def test_after_close_not_recent(self):
        close=AT.replace(hour=21,minute=1)
        self.ledger.health("opra","subscribed",close-timedelta(seconds=2))
        self.quote(close,close)
        self.assertFalse(self.view(close)["quotes"][0]["recent"])
if __name__=="__main__":unittest.main()
