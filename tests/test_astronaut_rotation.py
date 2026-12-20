import unittest
from astronaut_rotation import rotation, windows
from ameiva_assistant import research

AT = "2026-12-16T15:40:00+00:00"


def row(sym, sector, first=0, last=0):
    return dict(ticker=sym, sector=sector, price=100, vwap_est=99, change=1,
                momentum_5m_pct=last, momentum_15m_pct=first+last+first*last/100,
                bar_end_at=AT, fresh=True, session_class="REGULAR", current_session="REGULAR")


def sample():
    return [row("SPY","MARKET"), row("QQQ","MARKET")] + [
        row(s,"MEMORY",2,0) for s in ("AAA","BBB","CCC")] + [
        row("LITE","OPTICS",0.3,2), row("DDD","OPTICS",-1,1), row("EEE","OPTICS",-1,1)]


class RotationTest(unittest.TestCase):
    def test_compounding(self):
        self.assertAlmostEqual(windows(row("X","G",10,-10))[0],10)

    def test_turn(self):
        r = rotation({"rows":sample()},AT)
        self.assertEqual(r["early_leader"],"MEMORY")
        self.assertTrue(all(x["state"]=="BROAD_TURN" for x in r["rows"]))
        self.assertTrue(r["rows"][-1]["early_resilience"])
        self.assertFalse(r["execution_authorized"])
        self.assertIsNone(r["expected_value"])

    def test_outlier(self):
        rows = sample()
        rows[-1] = row("EEE","OPTICS",-1,-1)
        r = rotation({"rows":rows},AT)["rows"][-1]
        self.assertEqual(r["state"],"LIMITED_PEER_SUPPORT")
        self.assertEqual(r["positive_peers"],1)

    def test_bad_context(self):
        for edit in [dict(fresh=False),dict(bar_end_at="2026-12-16T15:39:00Z"),
                     dict(momentum_5m_pct=-100),dict(price=float("nan"))]:
            rows = sample()
            rows[-1].update(edit)
            self.assertFalse(rotation({"rows":rows},AT)["rows"])
        rows = sample()
        self.assertFalse(rotation({"rows":rows+[rows[-1]]},AT)["rows"])
        self.assertFalse(rotation({"rows":rows},"2026-12-16T15:43:00Z")["rows"])

    def test_open(self):
        at = "2026-12-16T14:35:00Z"
        rows = [dict(r,bar_end_at=at) for r in sample()]
        self.assertEqual(rotation({"rows":rows},at)["status"],"INCOMPLETE_OPENING_WINDOW")

    def test_tie(self):
        rows = sample()
        rows[-3:] = [row(s,"OPTICS",2,0) for s in ["DDD","EEE","LITE"]]
        self.assertEqual(rotation({"rows":rows},AT)["status"],"NO_CLEAR_EARLY_LEADER")

    def test_router(self):
        rows = sample()+[row("T"+str(i),"EXTRA",-2,-1) for i in range(39)]
        state = dict(asof=AT,market={"rows":rows})
        result = research("Remzztrades sector rotation for LITE",state)
        self.assertEqual(result["decision"],"PASS")
        self.assertIn("BROAD_TURN",result["answer"])
        self.assertEqual(len(result["evidence"]["rotation"]["rows"]),1)
        self.assertEqual(len(research("sector rotation",state)["evidence"]["rotation"]["rows"]),42)
