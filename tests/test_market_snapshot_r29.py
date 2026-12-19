import unittest
from datetime import datetime,timezone,timedelta
from ameiva_market_snapshot_r29 import canonicalize
AT=datetime(2026,12,18,16,0,tzinfo=timezone.utc)
def row(symbol,price=100,change=1,age=30,sector="SEMIS"):
    return {"ticker":symbol,"price":price,"change":change,"bar_end_at":(AT-timedelta(seconds=age)).isoformat(),"fresh":True,"session_class":"REGULAR","sector":sector}
class SnapshotTests(unittest.TestCase):
    def test_same_payload_same_identity(self):
        m={"scanner_path":"scan.csv","rows":[row("NVDA"),row("MU",change=-1),row("SPY",sector="MARKET")]}
        a=canonicalize(m,AT);b=canonicalize(m,AT+timedelta(seconds=1))
        self.assertEqual(a["snapshot_id"],b["snapshot_id"])
        self.assertEqual(a["synchronized_breadth"]["observed"],2)
        self.assertEqual(a["synchronized_breadth"]["advancing"],1)
        self.assertEqual(a["synchronized_breadth"]["declining"],1)
        self.assertFalse(a["execution_authorized"])
        self.assertNotIn("snapshot_id",m)
    def test_quarantine_and_exact_time_breadth(self):
        m={"rows":[row("NVDA"),row("NVDA",price=101),row("TSLA",age=-5),row("MU",price=-1),row("AMD",age=30),row("AVGO",age=60),row("IWM",age=200)]}
        x=canonicalize(m,AT)
        self.assertEqual({r["ticker"] for r in x["rows"]},{"AMD","AVGO","IWM"})
        self.assertEqual(len(x["quarantine"]),4)
        self.assertEqual(x["fresh_regular_count"],2)
        self.assertEqual(x["synchronized_breadth"]["observed"],1)
        self.assertFalse(x["rows"][-1]["fresh"])
    def test_naive_asof_rejected(self):
        with self.assertRaises(ValueError):canonicalize({"rows":[]},AT.replace(tzinfo=None))
if __name__=="__main__":unittest.main()
