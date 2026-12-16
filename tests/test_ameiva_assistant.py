import unittest
from unittest.mock import patch
from ameiva_assistant import research,choose,narrate
class AssistantTests(unittest.TestCase):
    def setUp(self):
        self.state={"asof":"2026-12-16T16:00:00+00:00","market":{"status":"STALE","rows":[{"ticker":"NVDA","price":120,"change":-1,"bar_at":"old","fresh":False}]},
            "contracts":{"status":"UNVERIFIED_QUOTES","rows":[{"ticker":"MU","expiry":"2026-12-18","strike":780,"side":"C","bid":30,"ask":31,"premium":3100,"breakeven":811}]},
            "historical_context":{"status":"MISSING_CONTEXT","symbols":{}},"tape":{"charts":{},"theses":[],"sector_breadth":[]},"research":{}}
    def test_named_company_and_routing(self):
        symbols,tools=choose("Why is Nvidia selling off?",self.state)
        self.assertEqual(symbols,["NVDA"]);self.assertIn("news",tools);self.assertIn("charts",tools)
    def test_stale_label(self):
        r=research("Analyze NVDA",self.state)
        self.assertIn("STALE",r["answer"]);self.assertEqual(r["decision"],"PASS")
    def test_contract_filter_and_no_ev(self):
        r=research("Compare Micron options",self.state)
        self.assertEqual(r["symbols"],["MU"]);self.assertIn("3100",r["answer"]);self.assertIn("no matching canonical dossier",r["answer"])
        self.assertNotIn("NVDA",r["answer"])
    def test_follow_up(self):
        self.assertEqual(choose("What about its options?",self.state,"NVDA")[0],["NVDA"])
    def test_no_external_call_by_default(self):
        with patch.dict("os.environ",{"AMEIVA_ENABLE_LLM":"0"}),patch("ameiva_assistant.urlopen") as f:
            r=research("Data health",self.state)
            self.assertEqual(narrate("Data health",r),r);f.assert_not_called()
    def test_unknown_forecast(self):
        r=research("Predict TSLA",self.state)
        self.assertIn("No matching canonical forecast",r["answer"])
    def test_empty_question(self):
        with self.assertRaises(ValueError):research("",self.state)
if __name__=="__main__":unittest.main()
