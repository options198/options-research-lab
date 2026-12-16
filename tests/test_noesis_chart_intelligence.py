import unittest
from datetime import datetime,timedelta,timezone
from noesis_chart_intelligence import normalize,analyze
from noesis_tape_context import summarize

class ChartTests(unittest.TestCase):
    def setUp(self):
        self.start=datetime(2026,12,16,14,30,tzinfo=timezone.utc)
        self.at=self.start+timedelta(minutes=25)
    def bars(self,n=5):
        return [dict(start_at=(self.start+timedelta(minutes=5*i)).isoformat(),end_at=(self.start+timedelta(minutes=5*(i+1))).isoformat(),open=100+i,high=102+i,low=99+i,close=101+i,volume=100) for i in range(n)]
    def test_range_break(self):
        r=analyze(self.bars(),self.at)
        self.assertEqual(r["status"],"DESCRIPTIVE");self.assertEqual(r["opening_high"],104)
        self.assertEqual(r["structure"],"ABOVE_RANGE_AND_VWAP")
        self.assertFalse(r["execution_authorized"])
    def test_gap(self):
        self.assertEqual(analyze(self.bars()[:2]+self.bars()[3:],self.at)["status"],"PASS")
    def test_stale(self):
        self.assertEqual(analyze(self.bars(),self.at+timedelta(minutes=8))["status"],"PASS")
    def test_future(self):
        self.assertEqual(analyze(self.bars(6),self.at)["status"],"PASS")
    def test_normalize_unfinished(self):
        class Frame:
            def iterrows(inner):
                return iter([(self.start+timedelta(minutes=5*i),dict(Open=100,High=101,Low=99,Close=100,Volume=1)) for i in range(6)])
        self.assertEqual(len(normalize(Frame(),self.at)),5)
    def test_contradiction_and_breadth(self):
        a=dict(ticker="AMD",sector="SEMIS",fresh=True,session_class="REGULAR",bar_at="same",bar_end_at=self.at.isoformat(),price=100,change=1,vwap_est=101,signal="BULLISH_WATCH")
        b=dict(ticker="SMH",sector="MARKET",fresh=True,session_class="REGULAR",bar_at="same",bar_end_at=self.at.isoformat(),price=100,change=2)
        r=summarize({"rows":[a,b]}, {}, {}, self.at)
        t=r["theses"][0]
        self.assertEqual(t["relative_daily_pp"],-1)
        self.assertTrue(t["contradictions"]);self.assertEqual(t["decision"],"PASS")
        self.assertEqual(r["sector_breadth"][0]["above_vwap"],0)
    def test_no_asynchronous_relative_strength(self):
        a=dict(ticker="AMD",sector="SEMIS",fresh=True,session_class="REGULAR",bar_at="a",bar_end_at=self.at.isoformat(),price=100,change=1,signal="NEUTRAL")
        b=dict(ticker="SMH",sector="MARKET",fresh=True,session_class="REGULAR",bar_at="b",bar_end_at=(self.at-timedelta(minutes=5)).isoformat(),price=100,change=2)
        self.assertIsNone(summarize({"rows":[a,b]}, {}, {}, self.at)["theses"][0]["relative_daily_pp"])
if __name__=="__main__":unittest.main()
