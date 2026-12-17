import unittest,json,tempfile,copy
from pathlib import Path
from datetime import datetime,timezone,timedelta
from ameiva_vendor_chain_r17 import read

class VendorReceiptTests(unittest.TestCase):
    def test_receipt_integrity(self):
        at=datetime(2026,12,17,20,55,tzinfo=timezone.utc)
        row=dict(contract_id="CRWV261218C00047000",underlying="CRWV",expiry="2026-12-18",side="C",strike=47,bid=4.6,ask=4.8,quote_at=None,captured_at=at.isoformat(),source="YAHOO_VENDOR_CHAIN",status="UNTIMED_VENDOR_OBSERVATION",metadata_valid=False,execution_authorized=False)
        base=dict(schema="VENDOR_CHAIN_R17",symbol="CRWV",captured_at=at.isoformat(),rows=[row],quote_timestamps_available=False,independently_authenticated=False,execution_authorized=False)
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"ameiva_vendor_chain"/"CRWV.json";p.parent.mkdir()
            def check(payload,when=at):
                p.write_text(json.dumps(payload))
                return read(root,"CRWV",when)
            self.assertEqual(check(base)["status"],"UNTIMED_VENDOR_CONTEXT")
            self.assertEqual(check(base,at+timedelta(minutes=6))["status"],"STALE_UNTIMED_VENDOR_CONTEXT")
            for key,value in [("bid",float("nan")),("bid",True),("bid",5),("source","OTHER"),("captured_at",(at+timedelta(seconds=1)).isoformat()),("implied_volatility_reported",-1)]:
                with self.subTest(key=key,value=value):
                    bad=copy.deepcopy(base);bad["rows"][0][key]=value
                    self.assertIsNone(check(bad))
            self.assertIsNone(check(dict(base,rows=[row,row])))
            self.assertIsNone(check(dict(base,independently_authenticated=True)))
            self.assertIsNone(check(dict(base,quote_timestamps_available=True)))
