import os,unittest
from unittest.mock import Mock,patch
from ameiva_model_probe import probe

class ProbeTests(unittest.TestCase):
    def test_no_approval_no_call(self):
        transport=Mock()
        self.assertEqual(probe(transport=transport)["status"],"BLOCKED_APPROVAL")
        transport.assert_not_called()
    def test_missing_configuration(self):
        with patch.dict(os.environ,{},clear=True):
            transport=Mock()
            self.assertEqual(probe(approved=True,transport=transport)["status"],"NOT_CONFIGURED")
            transport.assert_not_called()
    def test_schema_only_mock(self):
        config={"OPENAI_API_KEY":"fixture","AMEIVA_OPENAI_MODEL":"mock","AMEIVA_ENABLE_LLM":"1"}
        with patch.dict(os.environ,config,clear=True):
            transport=Mock(return_value={"status":"completed","output":[{"type":"function_call",
                "name":"connectivity_check","arguments":'{"nonce":"ameiva-probe-v1"}'}]})
            self.assertTrue(probe(approved=True,transport=transport)["verified"])
            self.assertFalse(transport.call_args.args[0]["store"])
