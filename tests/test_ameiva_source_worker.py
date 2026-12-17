import os,tempfile,unittest
from unittest.mock import patch,Mock
from ameiva_source_worker import cycle

class SourceWorkerTests(unittest.TestCase):
    def test_no_credentials_or_approval_no_options_request(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{"AMEIVA_OPRA_SYMBOLS":"SPY"},clear=True):
            capture=Mock()
            status=cycle(d,sec_capture=Mock(),chain_capture=capture,export_snapshot=Mock(),regular_session=True)
            self.assertEqual(status["OPRA:SPY"]["status"],"BLOCKED_APPROVAL_OR_CREDENTIALS")
            capture.assert_not_called()
    def test_configured_collection_preserves_unverified_status(self):
        config={"AMEIVA_OPRA_SYMBOLS":"SPY","AMEIVA_OPRA_COLLECTION_APPROVED":"1","APCA_API_KEY_ID":"test","APCA_API_SECRET_KEY":"test"}
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,config,clear=True):
            capture=Mock()
            status=cycle(d,sec_capture=Mock(),chain_capture=capture,export_snapshot=Mock(return_value={"rows":3}),regular_session=True)
            capture.assert_called_once()
            self.assertEqual(status["OPRA:SPY"]["status"],"CAPTURED_UNVERIFIED")
            self.assertEqual(status["OPRA:SPY"]["rows"],3)
    def test_no_after_hours_requests(self):
        config={"AMEIVA_OPRA_SYMBOLS":"SPY","AMEIVA_OPRA_COLLECTION_APPROVED":"1","APCA_API_KEY_ID":"test","APCA_API_SECRET_KEY":"test"}
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,config,clear=True):
            capture=Mock()
            status=cycle(d,sec_capture=Mock(),chain_capture=capture,export_snapshot=Mock(),regular_session=False)
            self.assertEqual(status["OPRA:SPY"]["status"],"OUTSIDE_REGULAR_SESSION")
            capture.assert_not_called()
