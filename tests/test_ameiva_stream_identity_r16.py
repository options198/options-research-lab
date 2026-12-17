"""R16 regression fixtures: no network or real credentials."""
import unittest
from datetime import datetime, timezone
from ameiva_option_stream_r14 import configuration, credentials

AT = datetime(2026,12,17,15,tzinfo=timezone.utc)
ENV = {"AMEIVA_ENABLE_OPTION_STREAM":"1",
       "AMEIVA_OPTION_STREAM_EXISTING_RIGHTS":"1",
       "APCA_API_KEY_ID":"fixture",
       "APCA_API_SECRET_KEY":"fixture",
       "AMEIVA_OPTION_STREAM_CONTRACTS":"CRWV261218C00047000"}

class StreamIdentityTests(unittest.TestCase):
    def test_reject_zero_strike_and_empty_root(self):
        for symbol in ("CRWV261218C00000000", ".261218C00047000"):
            with self.subTest(symbol=symbol), self.assertRaises(ValueError):
                configuration(dict(ENV, AMEIVA_OPTION_STREAM_CONTRACTS=symbol), AT)

    def test_naive_clock_rejected(self):
        with self.assertRaises(ValueError):
            configuration(ENV, AT.replace(tzinfo=None))

    def test_valid_contract_and_credential_rotation(self):
        self.assertEqual(configuration(ENV, AT), ("indicative", ["CRWV261218C00047000"]))
        rotated = dict(ENV, APCA_API_SECRET_KEY="rotated")
        self.assertEqual(configuration(ENV, AT), configuration(rotated, AT))
        self.assertNotEqual(credentials(ENV), credentials(rotated))

if __name__ == "__main__":
    unittest.main()
