import unittest
from datetime import date,timedelta
from ameiva_vix_replay import run
class VixReplayTests(unittest.TestCase):
    def test_constant_fixture(self):
        s="DATE,CLOSE\n"+"".join(f"{date(2023,1,1)+timedelta(days=i)},20\n" for i in range(30))
        r=run(s)
        self.assertEqual(r["test_slots"],10)
        self.assertEqual(r["metrics"]["persistence"]["mae"],0)
        self.assertFalse(r["option_contract_validation"])
    def test_duplicate_rejected(self):
        with self.assertRaises(ValueError):run("DATE,CLOSE\n2023-01-01,20\n2023-01-01,21\n")
