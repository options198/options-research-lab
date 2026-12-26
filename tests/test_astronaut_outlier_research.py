import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from astronaut_outlier_research import ReplayLeg, MatchedPair, evaluate_pairs, audit_claims

UTC=timezone.utc
T=datetime(2026,1,15,15,0,tzinfo=UTC)
BOUNDARY=T-timedelta(days=1)
ROOT=Path(__file__).resolve().parents[1]

def leg(name="A",ask=.80,expiry_days=0,exit_bid=2.,source="synthetic"):
    return ReplayLeg("XYZ",name,"C",T,T-timedelta(seconds=1),T-timedelta(seconds=5),
                     T+timedelta(hours=6,days=expiry_days),T+timedelta(hours=1),
                     ask-.03,ask,10,10,exit_bid,
                     None if exit_bid is None else T+timedelta(hours=1),
                     source,True,True,source=="opra")

def pair(a=None,b=None,h="H03"):
    return MatchedPair(h,a or leg(),b or leg("B",1.40))

def check(ps,complete=True):
    return evaluate_pairs(ps,universe_complete=complete,split_at=BOUNDARY)

class TestOutlier(unittest.TestCase):
    def test_claims(self):
        a=audit_claims(ROOT/"research/astronaut_outlier_cases_r1.json")
        self.assertEqual(a["claims"],21)
        self.assertEqual((a["top10_calls"],a["top10_puts"],a["top10_same_day"],a["top10_multi_day"]),(9,1,2,8))
        self.assertEqual(a["decision"],"PASS")
        self.assertFalse(a["execution_authorized"])
        self.assertAlmostEqual(a["top10_reported_profit"],8651605.05,places=2)

    def test_synthetic_replay(self):
        a=check([pair()])
        self.assertEqual(a["results"]["H03"]["status"],"SYNTHETIC_MECHANICS_ONLY")
        self.assertGreater(a["results"]["H03"]["day_weighted_paired_excess"],0)
        self.assertFalse(a["promotion_authorized"])

    def test_short_expiry(self):
        a=check([pair(leg(),leg("B",1.4,expiry_days=7),"H01")])
        self.assertEqual(a["results"]["H01"]["resolved"],1)
        with self.assertRaises(ValueError):
            check([pair(leg(),leg("B",1.4),"H01")])

    def test_missing_exit(self):
        a=check([pair(leg(exit_bid=None))])
        self.assertEqual(a["results"]["H03"]["missing"],1)
        self.assertEqual(a["results"]["H03"]["status"],"INCOMPLETE")

    def test_zero_exit(self):
        a=check([pair(leg(exit_bid=0))])
        self.assertEqual(a["results"]["H03"]["candidate_mean_net_return"],-1)
        self.assertEqual(a["results"]["H03"]["candidate_total_loss_count"],1)

    def test_incomplete_universe(self):
        self.assertEqual(check([pair()],False)["results"]["H03"]["status"],"INCOMPLETE")

    def test_future_feature(self):
        with self.assertRaises(ValueError):
            check([pair(replace(leg(),feature_at=T+timedelta(seconds=1)))])

    def test_stale_quote(self):
        with self.assertRaises(ValueError):
            check([pair(replace(leg(),quote_at=T-timedelta(minutes=2)))])

    def test_invalid_exit_time(self):
        with self.assertRaises(ValueError):
            check([pair(replace(leg(),exit_quote_at=T+timedelta(minutes=59)))])

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            check([pair(),pair()])

    def test_preholdout(self):
        with self.assertRaises(ValueError):
            evaluate_pairs([pair()],split_at=T+timedelta(days=1))

    def test_unmatched(self):
        with self.assertRaises(ValueError):
            check([pair(b=replace(leg("B",1.4),symbol="ABC"))])

    def test_mixed_source(self):
        p=pair(leg(source="opra"),leg("B",1.4,source="opra"))
        p=replace(p,hypothesis="H01",baseline=replace(p.baseline,expiry=T+timedelta(days=3)))
        with self.assertRaises(ValueError):
            check([pair(),p])

    def test_unverified_opra(self):
        with self.assertRaises(ValueError):
            check([pair(replace(leg(source="opra"),source_verified=False),leg("B",1.4,source="opra"))])

    def test_unimplemented_event_contrast(self):
        with self.assertRaises(ValueError):
            check([pair(h="H04")])

    def test_no_data(self):
        self.assertEqual(check([])["status"],"NO_DATA")

    def test_nonfinite_cost(self):
        with self.assertRaises(ValueError):
            evaluate_pairs([pair()],split_at=BOUNDARY,slippage=float("nan"))

if __name__=="__main__":
    unittest.main()
