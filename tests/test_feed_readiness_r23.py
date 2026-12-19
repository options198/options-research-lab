import unittest,tempfile,json,hashlib
from pathlib import Path
from datetime import date,datetime,timezone
from ameiva_moomoo_discovery_r23 import select,configured
from ameiva_feed_audit_r23 import cycle

class FeedReadiness(unittest.TestCase):
    def test_config_refuses_unapproved_auto(self):
        with self.assertRaises(ValueError):configured({"AMEIVA_MOOMOO_AUTO_DISCOVERY":"1","AMEIVA_MOOMOO_SYMBOLS":"SPY"})
        self.assertEqual(configured({"AMEIVA_MOOMOO_AUTO_DISCOVERY":"1","AMEIVA_MOOMOO_EXISTING_RIGHTS":"1","AMEIVA_MOOMOO_SYMBOLS":"SPY,QQQ"}),("QQQ","SPY"))
    def test_setup_moomoo_is_opt_in(self):
        from setup_ameiva import profile
        with tempfile.TemporaryDirectory() as root:
            for f in ("requirements.txt","requirements-stream.txt","requirements-moomoo.txt"):
                (Path(root)/f).write_text(f)
            paths,base=profile(root,{})
            self.assertEqual([p.name for p in paths],["requirements.txt"])
            paths,both=profile(root,{"AMEIVA_MOOMOO_EXISTING_RIGHTS":"1","AMEIVA_ENABLE_OPTION_STREAM":"1"})
            self.assertEqual([p.name for p in paths],["requirements.txt","requirements-stream.txt","requirements-moomoo.txt"])
            self.assertNotEqual(base,both)
    def test_real_code_selection(self):
        d=date(2026,12,17)
        def row(code,side,k,**extra):
            return dict(code=code,strike_time="2026-12-18",option_type=side,strike_price=k,stock_owner="US.SPY",suspension=False)|extra
        a=row("US.SPY261218C00600000","CALL",600)
        b=row("US.SPY261218P00600000","PUT",600)
        c=row("US.SPY261218C00610000","CALL",610)
        self.assertEqual(select([a,b,c], "SPY",600,d,per_side=1),[a["code"],b["code"]])
        self.assertEqual(select([a,a,b], "SPY",600,d),[])
        self.assertEqual(select([a,b|{"stock_owner":"US.QQQ"}], "SPY",600,d),[])
        self.assertEqual(select([a,b|{"strike_time":"2026-12-16"}], "SPY",600,d),[])
    def test_zero_coverage_audited(self):
        with tempfile.TemporaryDirectory() as root:
            at=datetime(2026,12,17,19,tzinfo=timezone.utc)
            kw=dict(at=at,market_reader=lambda *_:{"rows":[],"status":"MISSING"},
              contract_reader=lambda *_:{"rows":[],"status":"MISSING"},stream_reader=lambda *_:{"quotes":[],"status":"MISSING_STREAM"},
              session_reader=lambda _:"REGULAR")
            r=cycle(root,**kw);cycle(root,**kw)
            files=list((Path(root)/"ameiva_feed_audit").glob("*.json"))
            self.assertEqual(len(files),1)
            raw=files[0].read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),files[0].stem)
            self.assertEqual(json.loads(raw)["option_observations"],0)
            self.assertFalse(r["execution_authorized"])
    def test_rejection_reasons_audited(self):
        with tempfile.TemporaryDirectory() as root:
            r=cycle(root,at=datetime.now(timezone.utc),market_reader=lambda *_:{"rows":[{}]},
                contract_reader=lambda *_:{"rows":[{"status":"MISSING_METADATA","quote_integrity":{"missing_fields":["quote_at"]}}]},
                stream_reader=lambda *_:{"quotes":[{"status":"INDICATIVE_NOT_EXECUTABLE"}]},session_reader=lambda _:"REGULAR")
            self.assertEqual(r["missing_fields"],{"quote_at":1})
            self.assertEqual(r["recent_reported_opra"],0)
if __name__=="__main__":unittest.main()
