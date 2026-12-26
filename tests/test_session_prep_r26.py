import unittest
from datetime import datetime,date,timedelta,timezone
from zoneinfo import ZoneInfo
from ameiva_session_prep_r26 import build
ET=ZoneInfo("America/New_York")
def bounds(d):
    if d.weekday()>=5 or d==date(2026,12,25):return None
    return datetime(d.year,d.month,d.day,9,30,tzinfo=ET),datetime(d.year,d.month,d.day,13 if d==date(2026,12,24) else 16,tzinfo=ET)
def row(title,t):
    return {"title":title,"published_at":t.isoformat(),"status":"UNVERIFIED_VENDOR_HEADLINE","symbols":["SPY"]}
class SessionPrepTests(unittest.TestCase):
    def test_holiday_early_close_and_future_rejection(self):
        at=datetime(2026,12,24,18,tzinfo=ET)
        close=at.replace(hour=13)
        captured=at-timedelta(minutes=1)
        rows=[row("Before close",close-timedelta(seconds=1)),row("Market event",close+timedelta(hours=1)),
              row("Market event",close+timedelta(hours=2)),row("Future",at),row("Later",at+timedelta(hours=1))]
        result=build(at,{"captured_at":captured.isoformat()},rows,bounds)
        self.assertEqual(result["status"],"NEXT_SESSION_PREP")
        self.assertEqual(datetime.fromisoformat(result["previous_close"]),close)
        self.assertEqual(datetime.fromisoformat(result["session_open"]).astimezone(ET).date(),date(2026,12,28))
        self.assertEqual(result["headline_count"],1)
        self.assertEqual(result["headlines"][0]["title"],"Market event")
        self.assertFalse(result["execution_authorized"])
    def test_stale_and_invalid_receipt(self):
        at=datetime(2026,12,17,19,tzinfo=ET)
        for receipt in [None,(at+timedelta(minutes=1)).isoformat(),at.replace(tzinfo=None).isoformat()]:
            r=build(at,{"captured_at":receipt},[row("Headline",at-timedelta(hours=1))],bounds)
            self.assertEqual(r["coverage_status"],"UNAVAILABLE")
            self.assertEqual(r["headlines"],[])
        r=build(at,{"captured_at":(at-timedelta(hours=1)).isoformat()},[],bounds)
        self.assertEqual(r["coverage_status"],"STALE_VENDOR_CONTEXT")
        self.assertFalse(r["worldwide_coverage_verified"])
    def test_regular_target_today(self):
        at=datetime(2026,12,17,11,tzinfo=ET)
        r=build(at,{"captured_at":at.isoformat()},[],bounds)
        self.assertEqual(r["status"],"CURRENT_SESSION_CONTEXT")
        self.assertEqual(datetime.fromisoformat(r["session_open"]).astimezone(ET).date(),at.date())
if __name__=="__main__":unittest.main()
