import unittest
import tempfile
import json
from datetime import date, datetime
from unittest.mock import patch

from astronaut_horizons import endpoints, levels, stamp
from ameiva_assistant import research
from noesis_market_context import collect

AT = "2026-12-16T15:00:00Z"


class Horizons(unittest.TestCase):
    def setUp(self):
        self.daily, self.weekly = endpoints(date(2026,12,16))
        self.rows = {k: {"close":100} for k in self.daily + self.weekly}

    def test_divergence(self):
        self.rows[self.weekly[-1]]["close"] = 107
        self.rows[self.daily[-1]]["close"] = 70
        r = levels(self.rows, AT)
        self.assertEqual((r["weekly_state"],r["daily_state"]),("ABOVE_BOTH","LOWER"))
        self.assertAlmostEqual(r["ema13"],101)
        self.assertAlmostEqual(r["sma20"],100.35)
        self.assertFalse(r["execution_authorized"])

    def test_lookahead(self):
        before = levels(self.rows,AT)
        self.rows["2026-12-16"] = {"close":999}
        self.rows["2026-12-18"] = {"close":999}
        self.assertEqual(before,levels(self.rows,AT))
        self.assertEqual(before["daily_state"],"FLAT")
        self.assertEqual(before["weekly_end"],"2026-12-11")

    def test_holiday(self):
        self.assertEqual(endpoints(date(2026,4,3))[1][-1],"2026-04-02")

    def test_bad_history(self):
        for x in (False,0,float("nan"),float("inf")):
            self.rows[self.weekly[0]]["close"] = x
            self.assertEqual(levels(self.rows,AT)["status"],"WAIT_HISTORY")
        del self.rows[self.weekly[0]]
        self.assertEqual(levels(self.rows,AT)["status"],"WAIT_HISTORY")

    def test_context_and_router(self):
        item = {"horizon_levels":levels(self.rows,AT)}
        ctx = dict(status="DESCRIPTIVE_UNVERIFIED",started_at=AT,captured_at=AT,
                   symbols={"MU":item,"AMD":item})
        for at, n in [(AT,1),("2026-12-16T15:31:00Z",0),("2026-12-16T14:59:00Z",0)]:
            r = research("jtsla4 MU",dict(asof=at,historical_context=ctx))
            self.assertEqual(len(r["evidence"]["horizon_levels"]["rows"]),n)
            self.assertEqual(r["decision"],"PASS")
            self.assertIn("positioning unavailable",r["answer"])

    def test_capture(self):
        class Provider:
            def history(inner,**kw):
                return inner
            def iterrows(inner):
                for key in self.rows:
                    yield datetime.fromisoformat(key),dict(Open=100,Close=100)
        with tempfile.TemporaryDirectory() as root, patch("noesis_market_context.datetime") as dt:
            dt.now.return_value = stamp(AT)
            dt.fromisoformat = datetime.fromisoformat
            path = collect(root,symbols=["SNDK"],provider=lambda _:Provider(),news=False)
            item = json.loads(path.read_text())["symbols"]["SNDK"]
            self.assertEqual(item["horizon_levels"]["daily_state"],"FLAT")
