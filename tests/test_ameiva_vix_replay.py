import unittest
from datetime import date,timedelta
from ameiva_vix_replay import run
class VixReplayTests(unittest.TestCase):
    def test_constant_fixture(self):
        from exchange_calendars import get_calendar
        days=get_calendar("XNYS").sessions_in_range("2022-11-01","2025-12-31")
        s="DATE,CLOSE\n"+"".join(f"{d.date()},20\n" for d in days)
        r=run(s)
        self.assertEqual(r["test_slots"],751)
        self.assertEqual(r["metrics"]["persistence"]["mae"],0)
        self.assertFalse(r["option_contract_validation"])
    def test_duplicate_rejected(self):
        with self.assertRaises(ValueError):run("DATE,CLOSE\n2023-01-01,20\n2023-01-01,21\n")
