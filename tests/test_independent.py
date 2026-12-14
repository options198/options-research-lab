import unittest,pandas as pd
from independent_data import normalize
class IndependentTests(unittest.TestCase):
    def setUp(self):
        self.c=pd.DataFrame([dict(contract_id='SPY240119C00470000',symbol='SPY',expiration='2024-01-19',strike=470,type='call',bid=4,ask=4.1,bid_size=5,ask_size=5,date='2024-01-02',implied_volatility=.2)])
        self.s=pd.DataFrame([dict(date='2024-01-02',close=470)])
    def test_source(self):
        r,a=normalize(self.c,self.s,'SPY',['2024-01-02']);self.assertEqual(r[0].source,'dubach_mirror_eod');self.assertFalse(a['deliverables_verified'])
    def test_no_spot(self):
        with self.assertRaises(ValueError):normalize(self.c,self.s,'SPY',['2024-01-03'])
    def test_duplicate(self):
        with self.assertRaises(ValueError):normalize(pd.concat([self.c,self.c]),self.s,'SPY',['2024-01-02'])
