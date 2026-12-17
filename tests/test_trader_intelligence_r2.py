import unittest
from ameiva_trader_intelligence_r2 import analyze, REGISTRY

def row(ticker,sector="SEMIS",**kw):
    return dict({"ticker":ticker,"sector":sector,"fresh":True,"session_class":"REGULAR",
          "current_session":"REGULAR","bar_end_at":"2026-12-16T15:40:00+00:00",
          "price":99,"vwap_est":101,"opening_low":100,"opening_high":105,"change":5,
          "momentum_5m_pct":-1,"momentum_15m_pct":-2},**kw)

class TraderR2(unittest.TestCase):
    def test_fading_positive_gap(self):
        a=analyze({"rows":[row("AMD"),row("SMH","MARKET",change=2,momentum_5m_pct=-.1,momentum_15m_pct=-.2)]})
        self.assertEqual(a["rows"][0]["hypothesis"],"GAP_STRENGTH_FADING")
        self.assertEqual(a["rows"][0]["decision"],"PASS")
        self.assertIsNone(a["rows"][0]["probability"])
        self.assertFalse(a["execution_authorized"])
    def test_misalignment(self):
        a=analyze({"rows":[row("AMD"),row("SMH","MARKET",bar_end_at="other")]})
        self.assertEqual(a["rows"][0]["hypothesis"],"WAIT_DATA")
    def test_missing_and_nonfinite(self):
        for value in (None,float("nan"),True):
            a=analyze({"rows":[row("AMD",momentum_5m_pct=value),row("SMH","MARKET")]})
            self.assertEqual(a["rows"][0]["hypothesis"],"WAIT_DATA")
    def test_closed_session(self):
        self.assertEqual(analyze({"rows":[row("AMD",current_session="AFTER_HOURS")]})["rows"],[])
    def test_duplicate_benchmark(self):
        a=analyze({"rows":[row("AMD"),row("SMH","MARKET"),row("SMH","MARKET")]})
        self.assertEqual(a["rows"][0]["hypothesis"],"WAIT_DATA")
    def test_registry(self):
        self.assertEqual(len(REGISTRY),14)

if __name__=="__main__": unittest.main()
