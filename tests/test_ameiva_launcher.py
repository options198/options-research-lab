import json
import unittest
from io import BytesIO
from unittest.mock import patch, MagicMock
from ameiva_build import DESK_REVISION
from start_ameiva import ready, select_port, WORKSPACE_PORTS
from noesis_workspace import RELEASE


class LauncherHealthTests(unittest.TestCase):
    def response(self, release, revision=DESK_REVISION):
        payload = {
            "service": "ameiva-terminal",
            "status": "ok",
            "release": release,
            "desk_revision": revision,
            "python_backend": "connected",
            "modules_ready": True,
        }
        context = MagicMock()
        context.__enter__.return_value = BytesIO(json.dumps(payload).encode())
        return context

    def test_launcher_and_backend_release_match(self):
        with patch("start_ameiva.build_opener") as opener:
            opener.return_value.open.return_value = self.response(RELEASE)
            self.assertTrue(ready(8766))

    def test_old_release_is_not_mistaken_for_current_service(self):
        with patch("start_ameiva.build_opener") as opener:
            opener.return_value.open.return_value = self.response("0.4.0-founder-rc4")
            self.assertFalse(ready(8766))

    def test_same_release_old_desk_is_not_current(self):
        with patch("start_ameiva.build_opener") as opener:
            opener.return_value.open.return_value=self.response(RELEASE,"R14")
            self.assertFalse(ready(8766))

    def test_port_selection_skips_both_default_ports(self):
        with patch("start_ameiva.available", side_effect=lambda port: port == 8768):
            self.assertEqual(select_port(), 8768)

    def test_port_selection_fails_closed_when_entire_pool_is_occupied(self):
        with patch("start_ameiva.available", return_value=False):
            self.assertIsNone(select_port())

    def test_launcher_has_more_than_two_fallback_ports(self):
        self.assertEqual(WORKSPACE_PORTS[0], 8766)
        self.assertEqual(WORKSPACE_PORTS[1], 8767)
        self.assertGreater(len(WORKSPACE_PORTS), 2)


if __name__ == "__main__":
    unittest.main()
