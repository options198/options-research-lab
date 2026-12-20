import unittest
import pandas as pd
import exchange_calendars as xc
from ameiva_mirror_holdout import normalize

class MirrorTests(unittest.TestCase):
    def fixture(self):
        days=xc.get_calendar("XNYS").sessions_in_range("2024-01-01","2024-12-31")
        spot=pd.DataFrame({"date":days,"close":[470.]*len(days)})
        opts=pd.DataFrame([dict(contract_id="SPY240119C00470000",symbol="SPY",expiration="2024-01-19",strike=470,type="call",date="2024-01-03",bid=2,ask=2.1,bid_size=10,ask_size=20,implied_volatility=.2)])
        return opts,spot
    def test_preserve_quote_and_mark_unverified(self):
        opts,spot=self.fixture()
        rows,days,audit=normalize(opts,spot,2024)
        self.assertEqual(rows[0].bid,2)
        self.assertEqual(rows[0].source,"dubach_mirror_eod_unverified")
        self.assertFalse(audit["independent_authentication"])
    def test_missing_calendar_close_blocks(self):
        opts,spot=self.fixture()
        with self.assertRaises(ValueError):normalize(opts,spot.iloc[1:],2024)
    def test_duplicate_blocks(self):
        opts,spot=self.fixture()
        with self.assertRaises(ValueError):normalize(pd.concat([opts,opts]),spot,2024)
