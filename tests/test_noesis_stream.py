import json
import unittest
from datetime import datetime, timedelta, timezone
from noesis_stream import Ledger, CANDIDATES

START = datetime(2026, 12, 16, 14, 30, tzinfo=timezone.utc)


class StreamTests(unittest.TestCase):
    def setUp(self):
        self.ledger = Ledger(":memory:")

    def tearDown(self):
        self.ledger.db.close()

    def bar(self, i, price=420):
        at = START + timedelta(minutes=i)
        return {"T":"b","S":"AMD","t":at.isoformat(),
                "o":price,"h":price+1,"l":price-1,"c":price,"v":100,"vw":price}

    def seed(self, missing=None, late=False):
        self.ledger.health("iex","subscribed",START+timedelta(minutes=1 if late else -1))
        for i in range(20):
            if i != missing:
                b = self.bar(i, 428 if i >= 15 else 420)
                self.ledger.record("iex",b,START+timedelta(minutes=i+1,seconds=1))

    def signals(self):
        return self.ledger.db.execute("SELECT status,detail FROM signals").fetchall()

    def test_structural_signal_not_fill(self):
        self.seed()
        rows=self.signals()
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][0],"SIGNAL_ONLY")
        self.assertIn("execution",json.loads(rows[0][1])["missing"])

    def test_gap_blocks_signal(self):
        self.seed(missing=5)
        self.assertEqual(self.signals(),[])

    def test_late_start_blocks_signal(self):
        self.seed(late=True)
        self.assertEqual(self.signals(),[])

    def test_duplicate_event(self):
        event=self.bar(0)
        self.assertIsNotNone(self.ledger.record("iex",event,START+timedelta(minutes=1)))
        self.assertIsNone(self.ledger.record("iex",event,START+timedelta(minutes=1,seconds=1)))
        self.assertEqual(self.ledger.db.execute("SELECT COUNT(*) FROM events").fetchone()[0],1)

    def test_stale_bar_blocks_signal(self):
        self.ledger.health("iex","subscribed",START-timedelta(minutes=1))
        for i in range(19):
            self.ledger.record("iex",self.bar(i),START+timedelta(minutes=i+1))
        self.ledger.record("iex",self.bar(19,428),START+timedelta(minutes=23))
        self.assertEqual(self.signals(),[])

    def test_option_quote_is_capture_only(self):
        event={"T":"q","S":CANDIDATES["AMD"][0],"t":START.isoformat(),"bp":4.0,"ap":4.1,"bs":10,"as":10}
        self.ledger.record("indicative",event,START)
        self.assertEqual(self.signals(),[])
        self.assertEqual(self.ledger.db.execute("SELECT feed FROM events").fetchone()[0],"indicative")

    def test_reconnect_blocks_signal(self):
        self.ledger.health("iex","subscribed",START-timedelta(minutes=1))
        for i in range(19):
            self.ledger.record("iex",self.bar(i),START+timedelta(minutes=i+1))
        self.ledger.health("iex","disconnected",START+timedelta(minutes=19))
        self.ledger.health("iex","subscribed",START+timedelta(minutes=19,seconds=5))
        self.ledger.record("iex",self.bar(19,428),START+timedelta(minutes=20))
        self.assertEqual(self.signals(),[])

if __name__ == "__main__":
    unittest.main()
