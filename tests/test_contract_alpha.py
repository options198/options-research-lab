import unittest,numpy as np
from types import SimpleNamespace
from contract_alpha import contract_features,fixed_cost
class ContractTests(unittest.TestCase):
    def test_features(self):
        q=SimpleNamespace(iv=.3,strike=100,spot=100,dte=14,spread=.04);np.testing.assert_allclose(contract_features(q,.2),[.3,.1,0,14/365,.04])
    def test_invalid_iv(self):self.assertIsNone(contract_features(SimpleNamespace(iv=None),.2))
    def test_cost_frozen(self):
        r=dict(trade=True,pnl=10,net_return=.1,base_cost=100,exit_bid=1.2);self.assertAlmostEqual(fixed_cost(r,.05)['pnl'],10.35)
    def test_pass(self):
        r=dict(trade=False,pnl=0);self.assertEqual(fixed_cost(r,.10),r)
