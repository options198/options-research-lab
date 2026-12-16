import unittest,tempfile,json
from datetime import datetime,timezone,timedelta
from pathlib import Path
from noesis_market_context import metrics,headlines,read_context,daily_rows

class ContextTests(unittest.TestCase):
    def setUp(self):
        self.at=datetime(2026,12,16,16,tzinfo=timezone.utc)
    def test_returns_and_gap(self):
        rows={(self.at.date()-timedelta(days=300-i)).isoformat():{"close":100+i,"open":100+i} for i in range(260)}
        m=metrics(rows,rows)
        self.assertAlmostEqual(m["returns_pct"]["5"],100*(359/354-1))
        self.assertAlmostEqual(m["relative_returns_pp"]["252"],0)
        self.assertAlmostEqual(m["beta"],1)
        self.assertAlmostEqual(m["correlation"],1)
    def test_missing_history(self):
        m=metrics({"2026-12-15":{"close":100,"open":99}}, {})
        self.assertIsNone(m["returns_pct"]["5"]);self.assertIsNone(m["beta"])
    def test_misaligned_benchmark(self):
        r={(self.at.date()-timedelta(days=i)).isoformat():{"close":100+i,"open":100+i} for i in range(10,1,-1)}
        b=dict(r);b.pop(sorted(b)[-3])
        self.assertIsNone(metrics(r,b)["relative_returns_pp"]["5"])
    def test_news_chronology(self):
        x={"content":{"title":"Example","pubDate":self.at.isoformat(),"provider":{"displayName":"Test"}}}
        y={"title":"Future","providerPublishTime":int((self.at+timedelta(minutes=1)).timestamp())}
        r=headlines([x,x,y,{"title":"Missing time"}],self.at)
        self.assertEqual(len(r),1);self.assertEqual(r[0]["status"],"UNVERIFIED_VENDOR_METADATA")
    def test_context_staleness_and_authorization(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"noesis_context_1.json"
            p.write_text(json.dumps({"captured_at":(self.at-timedelta(hours=1)).isoformat(),"symbols":{},"execution_authorized":True}))
            r=read_context(d,self.at)
            self.assertEqual(r["status"],"STALE_CONTEXT")
            self.assertFalse(r["execution_authorized"]);self.assertFalse(r["training_authorized"])
    def test_current_day_excluded(self):
        class Frame:
            def iterrows(inner):
                return iter([(self.at-timedelta(days=1),{"Close":100,"Open":99}),(self.at,{"Close":110,"Open":109})])
        r=daily_rows(Frame(),self.at)
        self.assertEqual(len(r),1)
if __name__=="__main__":unittest.main()
