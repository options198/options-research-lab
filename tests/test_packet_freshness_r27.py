import unittest
from datetime import datetime,timedelta,timezone
from ameiva_packet_freshness_r27 import classify
from ameiva_ticker_r24 import packet_summary
AT=datetime(2026,12,18,16,tzinfo=timezone.utc)
def packet(age=0,kind="PROSPECTIVE_RESEARCH",cached=False):
    return {"cached":cached,"result":{"symbol":"SPY","decision_at":(AT-timedelta(seconds=age)).isoformat(),
        "data_kind":kind,"horizons":{"60":{"contracts":[{"contract_id":"FIXTURE"}]}}}}
class PacketFreshnessTests(unittest.TestCase):
    def test_future_cannot_show_contracts(self):
        w=packet(-1)
        r=classify(w,AT)
        self.assertEqual(r["status"],"FUTURE_PACKET_REJECTED")
        self.assertFalse(r["recent"])
        self.assertEqual(packet_summary(w,AT)["horizons"],{})
    def test_cached_recent_is_not_current(self):
        w=packet(1,cached=True)
        r=classify(w,AT)
        self.assertEqual(r["status"],"CACHED_RESEARCH")
        self.assertTrue(r["display_evidence"])
        self.assertFalse(r["recent"])
    def test_true_age_boundaries(self):
        self.assertTrue(classify(packet(5),AT)["recent"])
        self.assertFalse(classify(packet(5.001),AT)["recent"])
        self.assertEqual(classify(packet(6),AT)["status"],"STALE_RESEARCH")
    def test_missing_or_naive_clock_blocks(self):
        w=packet()
        for at in (None,AT.replace(tzinfo=None)):
            self.assertEqual(classify(w,at)["status"],"INVALID_PACKET_CHRONOLOGY")
        w["result"]["decision_at"]=AT.replace(tzinfo=None).isoformat()
        self.assertEqual(packet_summary(w,AT)["horizons"],{})
    def test_synthetic_is_separate(self):
        w=packet(2,kind="SYNTHETIC")
        r=packet_summary(w,AT)
        self.assertEqual(r["freshness"]["status"],"HISTORICAL_OR_SYNTHETIC_RESEARCH")
        self.assertFalse(r["freshness"]["recent"])
        self.assertFalse(r["execution_authorized"])
    def test_malformed_cache_marker(self):
        w=packet();w["cached"]="false"
        self.assertEqual(classify(w,AT)["status"],"INVALID_CACHE_MARKER")
    def test_historical_reconstruction(self):
        self.assertEqual(classify(packet(kind="HISTORICAL_RECONSTRUCTION"),AT)["status"],"HISTORICAL_OR_SYNTHETIC_RESEARCH")
    def test_unknown_type(self):
        self.assertEqual(classify(packet(kind="UNKNOWN"),AT)["status"],"UNKNOWN_PACKET_KIND")
if __name__=="__main__":unittest.main()
