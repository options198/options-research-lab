import os
import unittest
from unittest.mock import patch, Mock
from cloud_gateway.service import startup_diagnostics
from cloud_gateway.moomoo import GatewayError

KEYS = {"MOOMOO_APP_KEY": "test-key-never-log", "MOOMOO_PRIVATE_KEY": "test-pem-never-log",
        "ASTRONAUT_GATEWAY_TOKEN": "x" * 32}

class TestCloudStartup(unittest.TestCase):
    def test_missing_credentials(self):
        with patch.dict(os.environ, {}, clear=True):
            gateway = Mock()
            receipt = startup_diagnostics(gateway, "")
            self.assertEqual(receipt["status"], "CREDENTIALS_MISSING")
            gateway.get.assert_not_called()

    def test_sanitized_failure(self):
        with patch.dict(os.environ, KEYS, clear=True):
            gateway = Mock()
            gateway.get.side_effect = GatewayError("secret-value-never-log")
            receipt = startup_diagnostics(gateway, KEYS["ASTRONAUT_GATEWAY_TOKEN"])
            self.assertEqual(receipt["permissions"]["status"], "DATA_UNAVAILABLE")
            self.assertNotIn("secret-value", str(receipt))
            self.assertNotIn("test-key", str(receipt))
            self.assertEqual(gateway.get.call_count, 1)

    def test_success_counts_only(self):
        with patch.dict(os.environ, KEYS, clear=True):
            gateway = Mock()
            gateway.get.side_effect = [
                {"permissions": {"private_account": "never-log"}},
                {"requested":47, "observed":47, "fresh":0, "session":{"state":"CLOSED"},
                 "rows":[{"provider_at":"timestamp", "provider_vwap":123}]},
                {"chain_count":50,"quoted_sample_count":1,"quotes":[{"option":{"delta":0.4,"option_implied_volatility":0.2}}]},
                {"completed_bars":90,"annualized_realized_volatility_20d":0.2}
            ]
            receipt = startup_diagnostics(gateway, KEYS["ASTRONAUT_GATEWAY_TOKEN"])
            self.assertEqual(receipt["scan"]["observed"],47)
            self.assertEqual(receipt["scan"]["fresh"],0)
            self.assertEqual(receipt["options"]["iv_present"],1)
            self.assertEqual(receipt["history"]["completed_bars"],90)
            self.assertNotIn("private_account", str(receipt))
            self.assertFalse(receipt["execution_authorized"])
