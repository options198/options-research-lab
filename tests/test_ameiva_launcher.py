import json
import unittest
from io import BytesIO
from unittest.mock import patch, MagicMock
from start_ameiva import ready
from noesis_workspace import RELEASE


class LauncherHealthTests(unittest.TestCase):
    def response(self, release):
        payload = {
            "service": "ameiva-terminal",
            "status": "ok",
            "release": release,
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


if __name__ == "__main__":
    unittest.main()
