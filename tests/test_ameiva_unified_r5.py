import unittest
from ameiva_unified_r5 import snapshot,disagreement,stock_fundamentals,catalyst_propagation

AT="2026-12-16T15:00:00+00:00"
def row(sym,sector,d,m5,m15,end=AT):
    return dict(ticker=sym,sector=sector,change=d,momentum_5m_pct=m5,momentum_15m_pct=m15,
                price=100,vwap_est=101,fresh=True,current_session="REGULAR",session_class="REGULAR",bar_end_at=end)
def source(**kw):return dict({"source_id":"fixture","fingerprint":"synthetic","rights_cleared":True,"public":True},**kw)

class R5(unittest.TestCase):
    def test_market_and_momentum_alignment(self):
        rows=[row("SPY","MARKET",-1,-.2,-.4),row("QQQ","MARKET",-1,-.2,-.4),
              row("SMH","MARKET",-1,-.2,-.4),row("AMD","SEMIS",3,-1,-2)]
        r=snapshot({"rows":rows},AT)
        self.assertEqual(r["market_regime"],"RISK_OFF_TAPE")
        self.assertEqual(r["rows"][0]["momentum_state"],"POSITIVE_DAILY_RS_FADING")
        self.assertIsNone(r["rows"][0]["sector_15m_percentile"])
        self.assertFalse(r["live_authorized"])
        self.assertEqual(snapshot({"rows":rows+[rows[0]]},AT)["status"],"MISSING_INDEX_CONTEXT")
        rows[0]["bar_end_at"]="2026-12-16T14:59:00+00:00"
        self.assertEqual(snapshot({"rows":rows},AT)["status"],"MISALIGNED_INDEX_CONTEXT")
    def test_disagreement_and_missing(self):
        def m(p):return {"result":{"status":"RESEARCH_DISTRIBUTION","up_weight":p}}
        r=disagreement({"60":{"unconditional":m(.4),"price_only":m(.7),"catalyst":m(.8)},"390":{}})
        self.assertEqual(r["60"]["status"],"DISAGREEMENT")
        self.assertEqual(r["390"]["status"],"MISSING_MODELS")
        self.assertFalse(r["60"]["calibrated"])
    def test_financial_comparability(self):
        common=dict(issuer="MU",basis="GAAP",currency="USD",period_months=3)
        a=source(**common,period_end="2026-09-30",published_at="2026-10-15T14:00:00Z",
                 captured_at="2026-10-15T14:00:01Z",revenue=120,eps=2,operating_income=30)
        b=source(**common,period_end="2025-09-30",published_at="2025-10-15T14:00:00Z",
                 captured_at="2025-10-15T14:00:01Z",revenue=100,eps=1,operating_income=20)
        r=stock_fundamentals(dict(issuer="MU",current=a,prior=b),"MU",AT)
        self.assertAlmostEqual(r["revenue_yoy"],.2)
        self.assertAlmostEqual(r["operating_margin_change"],.05)
        with self.assertRaises(ValueError):stock_fundamentals(dict(issuer="MU",current=a,prior=dict(b,basis="adjusted")),"MU",AT)
    def test_peer_window_and_relation(self):
        e=source(issuer="MU",published_at="2026-12-16T14:45:00Z",captured_at="2026-12-16T14:45:01Z")
        r=source(symbol="AMD",relationship="industry peer",relationship_source_id="fixture",
                 relationship_available_at="2026-12-15T14:00:00Z",published_at=AT,captured_at=AT,
                 before_at="2026-12-16T14:44:00Z",after_at=AT,benchmark="SMH",
                 benchmark_before_at="2026-12-16T14:44:00Z",benchmark_after_at=AT,
                 spot_before=100,spot_after=102,benchmark_before=100,benchmark_after=101)
        out=catalyst_propagation(e,[r],"MU",AT)
        self.assertGreater(out["rows"][0]["benchmark_relative_log"],0)
        with self.assertRaises(ValueError):catalyst_propagation(e,[dict(r,relationship_available_at=AT)],"MU",AT)

if __name__=="__main__":unittest.main()
