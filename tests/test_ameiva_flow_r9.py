import unittest
from ameiva_flow import analyze

AT="2026-12-16T15:00:00Z"
def trade(**kw):
    return dict(dict(id="a",condition="REGULAR_SINGLE_LEG",multiplier=100,
        trade_at=AT,quote_at=AT,captured_at=AT,delta_at=AT,spot_at=AT,
        bid=1,ask=2,price=2,quantity=1,spot=100,delta=.5,side="C",symbol="MU"),**kw)
def run(rows):
    return analyze(dict(schema="AMEIVA_FLOW_R1",source="synthetic",
        received_at=AT,window_start=AT,trades=rows),AT)

class FlowIntegrity(unittest.TestCase):
    def test_duplicate_order_invariance(self):
        a,b=trade(),trade(price=1)
        c=trade(id="b")
        x,y=run([a,b,c]),run([b,a,c])
        self.assertEqual(x,y)
        self.assertEqual(x["duplicates"],2)
        self.assertEqual(x["rows"][0]["estimated_signed_delta_notional"],5000)
        self.assertEqual(x["decision"],"PASS")
    def test_invalid_duplicate_cannot_poison_order(self):
        self.assertEqual(run([trade(),trade(price=-1)])["rows"],[])
    def test_overflow(self):
        x=run([trade(quantity=1e308),trade(id="b")])
        self.assertEqual(x["invalid"],1)
        self.assertEqual(x["rows"][0]["premium_dollars"],200)
    def test_malformed_row(self):
        self.assertEqual(run([None,trade()])["invalid"],1)

    def test_large_opposing_exposures_cancel(self):
        a=trade(spot=2e306,delta=.5)
        b=trade(id="b",spot=2e306,delta=.5,price=1)
        x=run([a,b])
        self.assertEqual(x["invalid"],0)
        self.assertEqual(x["rows"][0]["estimated_signed_delta_notional"],0)
        self.assertEqual(x["rows"][0]["observed"],2)

    def test_true_delta_overflow_still_rejected(self):
        x=run([trade(spot=2e306,delta=1)])
        self.assertEqual(x["invalid"],1)
        self.assertEqual(x["rows"],[])

    def test_zero_delta_large_spot(self):
        x=run([trade(spot=1e308,delta=0)])
        self.assertEqual(x["invalid"],0)
        self.assertEqual(x["rows"][0]["estimated_signed_delta_notional"],0)
