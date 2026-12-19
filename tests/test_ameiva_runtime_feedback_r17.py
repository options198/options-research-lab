import unittest
from datetime import datetime,timezone,timedelta
from ameiva_desk_r12 import build
from ameiva_news_relevance_r17 import mentions
from ameiva_desk_enrichment_r17 import enrich

AT=datetime(2026,12,17,19,35,tzinfo=timezone.utc)

def item(t):
    return {"headline":t,"published_at":AT.isoformat(),"publisher":"fixture"}
def row(symbol,**kwargs):
    return dict(ticker=symbol,fresh=True,session_class="REGULAR",bar_end_at=AT.isoformat(),price=103,change=3,**kwargs)

class RuntimeFeedbackTests(unittest.TestCase):
    def test_real_reported_headline_misattribution_and_dedup(self):
        oracle=item("Has Got Room to Go, Says Citizens Analyst Pat Walravens of Oracle Stock.")
        micron=item("Wells Fargo Cuts Micron Target 39% Hours Before Earnings")
        shared=item("CoreWeave Soars 9%, Nebius Up 10% on Anthropic’s $17 Billion Nvidia Chip Hunt")
        h={"CRWV":{"headlines":[oracle,shared]},"ORCL":{"headlines":[oracle]},"AAPL":{"headlines":[micron]},"MU":{"headlines":[micron]},"NVDA":{"headlines":[shared]}}
        desk=build({"historical_context":{"symbols":h}},AT)
        self.assertEqual(len(desk["symbols"]["CRWV"]["news"]),1)
        self.assertEqual(desk["symbols"]["CRWV"]["unmatched_headlines"],1)
        self.assertEqual(desk["symbols"]["AAPL"]["news"],[])
        self.assertEqual(len(desk["catalyst_feed"]),3)
        self.assertEqual(next(r["symbols"] for r in desk["catalyst_feed"] if r["title"]==shared["headline"]),["CRWV","NVDA"])
        self.assertFalse(mentions("Market is on a roll","ON"))
        self.assertFalse(mentions("Net profits rose","NET"))
        self.assertTrue(mentions("Cloudflare earnings","NET"))
    def test_gap_alignment_and_missing_symbols(self):
        r=row("CRWV",gap_pct=2,intraday_pct=100*(103/102-1))
        d={"symbols":{"CRWV":{"market":row("CRWV")},"IREN":{"market":None,"relative":{"old":True}}}}
        enrich(d,{"rows":[r,row("IREN")]},AT)
        self.assertEqual(d["symbols"]["CRWV"]["market"]["gap_pct"],2)
        self.assertIsNone(d["symbols"]["IREN"]["relative"])
        self.assertFalse(d["supplemental_scanner"]["canonical_inputs_changed"])
    def test_no_gap_from_wrong_time_or_price(self):
        for override in ({"bar_end_at":(AT-timedelta(minutes=1)).isoformat()},{"price":104}):
            d={"symbols":{"CRWV":{"market":row("CRWV")}}}
            r=dict(row("CRWV",gap_pct=2,intraday_pct=100*(103/102-1)),**override)
            enrich(d,{"rows":[r]},AT)
            self.assertNotIn("gap_pct",d["symbols"]["CRWV"]["market"])
    def test_vendor_chain_is_not_executable_and_uses_no_trade_time(self):
        from types import SimpleNamespace
        from ameiva_vendor_chain_r17 import normalize
        import pandas as pd
        base={"contractSymbol":"CRWV261218C00047000","strike":47,"bid":4.6,"ask":4.8,
              "lastTradeDate":AT,"impliedVolatility":1.4}
        chain=SimpleNamespace(calls=pd.DataFrame([base,dict(base,contractSymbol="NVDA261218C00047000"),
            dict(base,contractSymbol="CRWV261218C00048000",strike=48,bid=5,ask=4)]),puts=pd.DataFrame())
        rows=normalize("CRWV","2026-12-18",chain,51.56,AT)
        self.assertEqual(len(rows),1)
        self.assertIsNone(rows[0]["quote_at"])
        self.assertFalse(rows[0]["metadata_valid"])
        self.assertFalse(rows[0]["execution_authorized"])
        chain.calls=pd.DataFrame([base,base])
        self.assertEqual(normalize("CRWV","2026-12-18",chain,51.56,AT),[])
if __name__=="__main__":unittest.main()
