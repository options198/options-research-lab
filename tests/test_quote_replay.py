import unittest
from session_clock import EquitySessionClock
from quote_replay import replay,summarize

class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.clock=EquitySessionClock()
        self.slot=dict(id='1',selection='RESEARCH_CANDIDATE',contract_id='XYZC',symbol='XYZ',decision_at='2026-11-27T16:00:00Z',recorded_at='2026-11-27T16:00:01Z',expires_at='2026-12-04T21:00:00Z',horizon_minutes=60,horizon_basis=self.clock.basis)
        q=dict(contract_id='XYZC',symbol='XYZ',multiplier=100,standard_deliverable=True,verified=True,rights_cleared=True,source_id='synthetic',fingerprint='fixture',bid_size=1,ask_size=1)
        self.a=dict(q,quote_at='2026-11-27T16:00:02Z',available_at='2026-11-27T16:00:03Z',bid=1.9,ask=2.)
        self.b=dict(q,quote_at='2026-11-27T17:00:01Z',available_at='2026-11-27T17:00:02Z',bid=3.,ask=3.1)
    def run_replay(self):return replay(self.slot,self.a,self.b,observed_by='2026-11-27T17:01:00Z',clock=self.clock)
    def test_net(self):
        r=self.run_replay();self.assertEqual(r['status'],'QUOTE_PROXY');self.assertAlmostEqual(r['pnl'],94.7);self.assertFalse(r['actual_fill_verified'])
    def test_hindsight(self):
        self.slot['recorded_at']='2026-11-27T16:00:02Z';self.assertEqual(self.run_replay()['status'],'UNRESOLVED_ENTRY')
    def test_missing(self):
        self.b=None;r=self.run_replay();self.assertEqual(r['status'],'UNRESOLVED_EXIT');self.assertIsNone(summarize([r])['total_pnl'])
    def test_wrong_contract(self):
        self.b['contract_id']='OTHER';self.assertEqual(self.run_replay()['status'],'UNRESOLVED_EXIT')
    def test_pass(self):
        self.slot['selection']='PASS';self.assertEqual(self.run_replay()['pnl'],0)
    def test_basis(self):
        self.slot['horizon_basis']='elapsed_utc'
        with self.assertRaises(ValueError): self.run_replay()
