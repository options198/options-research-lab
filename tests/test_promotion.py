import unittest
from promotion import audit_gate
from real_study import summarize
class TestGate(unittest.TestCase):
    def test_empty_summary(self):
        s=summarize([{'status':'UNRESOLVED_EXIT'}]);self.assertEqual(s['resolved'],0);self.assertIsNone(s['mean_return']);self.assertIsNone(s['return_bootstrap_95pct'])
    def test_drawdown(self):
        s=summarize([{'status':'QUOTE_PROXY','pnl':x,'net_return':x/100} for x in [20,-10,-15,30]]);self.assertEqual(s['closed_drawdown'],25);self.assertEqual(s['pnl'],25)
    def test_gate_fail_closed(self):
        a={'resolved':100,'signals':100,'mean_return':.1,'return_bootstrap_95pct':[.01,.2],'pnl':100}
        report={'production_authorized':False,'results':{'0.01':{'x':{'all':a,'jul_sep':a,'oct_dec':a}},'0.05':{'x':{'all':a}}}}
        result=audit_gate(report);self.assertFalse(result['live_authorized']);self.assertIn('independent_holdout',result['strategy_gates']['x']['failed'])
    def test_reject_live(self):
        with self.assertRaises(ValueError): audit_gate({'production_authorized':True})
