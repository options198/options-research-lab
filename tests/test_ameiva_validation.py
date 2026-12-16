import tempfile,unittest
from datetime import datetime,timezone,timedelta
from ameiva_validation import freeze,evaluate
class ValidationTests(unittest.TestCase):
    def fixture(self):
        at=datetime(2026,12,16,16,tzinfo=timezone.utc);target=at+timedelta(hours=1)
        c={"contract_id":"TEST","passes_provisional_model_filters":True,"quote":{"ask":2,"quote_at":at.isoformat()},"modeled_net_ev":10,"joint_stress_ev":1}
        p={"data_kind":"PROSPECTIVE_RESEARCH","decision":"PASS","decision_at":at.isoformat(),"symbol":"NVDA","horizons":{"60":{"target_at":target.isoformat(),"contracts":[c]}}}
        return at,target,p
    def test_freeze_and_missing_exit(self):
        at,target,p=self.fixture()
        with tempfile.TemporaryDirectory() as root:
            freeze(root,p,60,"TEST",at)
            self.assertEqual(evaluate(root,[],at)["rows"][0]["status"],"PENDING")
            self.assertEqual(evaluate(root,[],target)["unresolved"],1)
            q={"contract_id":"TEST","quote_at":target.isoformat(),"captured_at":target.isoformat(),"bid":3,"ask":3.1,"bid_size":1,"source_id":"synthetic"}
            r=evaluate(root,[q],target)
            self.assertAlmostEqual(r["mean_resolved_hypothetical_pnl"],96.7)
            self.assertFalse(r["actual_fills"]);self.assertFalse(r["independent_profitability_verified"])
            self.assertEqual(evaluate(root,[q,dict(q,bid=2.9)],target)["rows"][0]["status"],"AMBIGUOUS_EXIT")
    def test_reject_retrospective_registration(self):
        at,target,p=self.fixture()
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):freeze(root,p,60,"TEST",target)
if __name__=="__main__":unittest.main()
