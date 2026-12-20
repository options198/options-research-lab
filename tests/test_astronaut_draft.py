import unittest
from unittest.mock import patch
import tempfile
import ameiva_lab as lab
from ameiva_assistant import research
from ameiva_chart_feed import collect
from astronaut_research_cache import SYMBOLS

CASE=dict(side="C",spot=100,strike=100,target=103,quantity=2,paid=2,iv=40,drop=10,
          hours=48,spread=.06,rate=4)


class LabTest(unittest.TestCase):
    def test_long_call_and_put_expiry(self):
        for side,target,be in [("C",103,102),("P",97,98)]:
            r=lab.manual(dict(CASE,side=side,target=target))
            self.assertEqual(r["expiry_breakeven_before_fees"],be)
            self.assertEqual(r["rows"][-1]["base"]["target_net"],198.7)
            self.assertEqual(r["rows"][-1]["base"],r["rows"][-1]["stress"])
            self.assertFalse(r["live_authorized"])
            self.assertIsNone(r["probability"])
            self.assertAlmostEqual(r["required_exit_bid"],2.033)
            self.assertEqual(r["premium"],400)
            self.assertEqual(r["rows"][-1]["base"]["unchanged_net"],-401.3)

    def test_lower_iv_changes_required_move(self):
        for side,sign in [("C",1),("P",-1)]:
            r=lab.manual(dict(CASE,side=side))["rows"][0]
            self.assertGreater(sign*(r["stress"]["required_spot"]-r["base"]["required_spot"]),0)
            self.assertLess(r["stress"]["target_net"],r["base"]["target_net"])

    def test_input_quality(self):
        for kw in (dict(quantity=True),dict(quantity=2.1),dict(side="Z"),dict(strike=-1),
                   dict(iv=float("nan")),dict(drop=40),dict(hours=0)):
            with self.assertRaises(ValueError):
                lab.manual(dict(CASE,**kw))


    def test_assistant(self):
        r=research("stress contract C 100 100 103 2 40 10 48 .06 4 2",{})
        self.assertEqual(r["decision"],"PASS")
        self.assertIn("Manual scenario",r["answer"])

    def test_coverage(self):
        with tempfile.TemporaryDirectory() as root, patch("ameiva_chart_feed.capture",side_effect=lambda s:{"symbol":s}):
            data=collect(root,provider=lambda s:s)
            self.assertEqual(len(SYMBOLS),47)
            self.assertEqual(set(data["charts"]),set(SYMBOLS))
            self.assertTrue(all(v["symbol"]==k for k,v in data["charts"].items()))

    def test_friday_cache_survives_weekend(self):
        from astronaut_research_cache import compact,calendar,stamp
        from astronaut_horizons import describe
        at=stamp("2026-12-18T22:00:00Z")
        bars=[dict(session=str(x.date()),open=100,close=101,high=102,low=99,volume=100,raw_close=101)
              for x in calendar().sessions_in_range("2026-01-05","2026-12-18")]
        item=compact("MU",bars,bars,[],at,at.isoformat())
        item["status"]="COMPLETED_SESSION_CONTEXT"
        ctx=dict(research_cache_status="OBSERVED_DAILY_CONTEXT",symbols={"MU":item})
        r=describe(ctx,"2026-12-20T18:00:00Z",["MU"])
        self.assertEqual(r["rows"][0]["weekly_end"],"2026-12-18")
        self.assertFalse(describe(ctx,"2026-12-21T22:00:00Z",["MU"])["rows"])
