import unittest
from ameiva_opportunities import build
class OpportunityDeskTests(unittest.TestCase):
    def test_only_canonical_positive_stress_passes_are_shortlisted(self):
        packet={"data_kind":"PROSPECTIVE_RESEARCH","decision_at":"2026-12-16T16:00:00+00:00","blockers":[],"horizons":{"60":{"target_at":"2026-12-16T17:00:00+00:00","contracts":[
            {"contract_id":"NVDA261218C00120000","decision":"PASS","passes_provisional_model_filters":True,"side":"C","strike":120,"expires_at":"2026-12-18","quote":{"contract_id":"NVDA261218C00120000","underlying":"NVDA","expiry":"2026-12-18","side":"C","strike":120,"multiplier":100,"standard_deliverable":True,"quote_verified":True,"rights_cleared":True,"bid":2,"ask":2.1,"quote_at":"2026-12-16T16:00:00+00:00","captured_at":"2026-12-16T16:00:00+00:00","source_id":"local","fingerprint":"quote-fingerprint","bid_size":10,"ask_size":12,"independently_authenticated":False},"premium_dollars":210,"modeled_net_ev":20,"joint_stress_ev":3,"full_premium_and_fees_at_risk":215,"positive_scenario_weight":.6,"probability_calibrated":False,"scenario_count":12,"matched_days":30,"comparison_rank_within_horizon":1},
            {"contract_id":"NVDA-C2","decision":"PASS","passes_provisional_model_filters":False,"modeled_net_ev":-1,"joint_stress_ev":-5}
        ]}}}
        packet["questions"]={k:{"status":"METADATA_ACCEPTED"} for k in ("event","expectations","outlook","priced_in")}
        state={"decision_packet":{"result":packet}}
        r=build({},{"theses":[{"ticker":"NVDA","screen":"BULLISH_WATCH","missing":["verified quotes"],"decision":"PASS"}]},{"rows":[{"ticker":"NVDA","status":"RESEARCH_ONLY_UNVERIFIED_QUOTE"}]},state)
        self.assertEqual(r["counts"]["candidates"],1)
        c=r["candidates"][0]
        self.assertEqual(c["contract_id"],"NVDA261218C00120000")
        self.assertEqual(c["candidate_type"],"PROSPECTIVE_RESEARCH")
        self.assertFalse(c["quote_authenticated"])
        self.assertTrue(c["quote_metadata_valid"])
        self.assertEqual(c["quote_metadata_status"],"REPORTED_METADATA_VALID_UNVERIFIED")
        self.assertFalse(c["probability_calibrated"])
        self.assertFalse(c["client_recommendation_authorized"])
        self.assertEqual(r["counts"]["watchlist"],1)
        self.assertEqual(r["counts"]["raw_contract_observations"],1)
    def test_no_dossier_never_promotes_raw_quote_to_candidate(self):
        r=build({},{"theses":[]},{"rows":[{"ticker":"TSLA","ask":1,"status":"RESEARCH_ONLY_UNVERIFIED_QUOTE"}]},{})
        self.assertEqual(r["status"],"NO_CANONICAL_CANDIDATES")
        self.assertEqual(r["counts"]["candidates"],0)
        self.assertEqual(r["counts"]["raw_contract_observations"],1)
        self.assertTrue(r["blockers"])
if __name__=="__main__":unittest.main()
