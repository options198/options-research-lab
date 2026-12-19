import tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from ameiva_shadow_r14 import capture,score,cohorts,adaptive_diagnostic,MODELS
from ameiva_option_stream_r14 import configuration

END=datetime(2026,12,16,15,0,tzinfo=timezone.utc)
AT=END+timedelta(seconds=2)
TARGET=END+timedelta(minutes=15)
def row(s,sector,spot=100,m5=.4,m15=.8):
    return {"Ticker":s,"Sector":sector,"Price":spot,"5m_%":m5,"15m_%":m15,"Gap_%":2,"Intraday_%":1,
            "Bar_Time_CT":(END-timedelta(minutes=1)).isoformat()}
def inputs():
    return [row("SPY","MARKET",100,.1,.2),row("QQQ","MARKET",100,.1,.2),row("CRWV","AI_INFRA")]

class ShadowTests(unittest.TestCase):
    def test_frozen_and_exact_target(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(capture(d,inputs(),{},AT)["frozen_cohorts"],1)
            self.assertEqual(capture(d,inputs(),{},AT)["frozen_cohorts"],0)
            self.assertEqual(score(d,AT)["counts"]["unresolved_slots"],1)
            wrong={"CRWV":{TARGET:(100,101,99,101,1)}}
            self.assertEqual(capture(d,[],wrong,TARGET+timedelta(minutes=1))["resolved_cohorts"],0)
            exact={"CRWV":{TARGET-timedelta(minutes=1):(100,101,99,101,1)}}
            self.assertEqual(capture(d,[],exact,TARGET+timedelta(minutes=1))["resolved_cohorts"],1)
            r=score(d,TARGET+timedelta(minutes=1))
            self.assertEqual(r["counts"]["resolved_slots"],1)
            self.assertAlmostEqual(r["day_balanced_brier"]["neutral"],.25)
            self.assertAlmostEqual(r["day_balanced_brier"]["momentum"],.16)
            self.assertFalse(r["adaptive_selection_authorized"])
    def test_no_future_or_duplicate_or_unaligned_cohort(self):
        self.assertEqual(list(cohorts(inputs(),END-timedelta(seconds=1))),[])
        self.assertEqual(list(cohorts(inputs()+[row("CRWV","AI_INFRA")],AT)),[])
        r=inputs();r[1]["Bar_Time_CT"]=(END-timedelta(minutes=2)).isoformat()
        self.assertEqual(list(cohorts(r,AT)),[])
        self.assertEqual(list(cohorts(inputs(),END+timedelta(minutes=3))),[])
    def test_future_outcome_not_scored(self):
        with tempfile.TemporaryDirectory() as d:
            capture(d,inputs(),{},AT)
            capture(d,[],{"CRWV":{TARGET-timedelta(minutes=1):(100,101,99,101,1)}},TARGET)
            self.assertEqual(score(d,AT)["counts"].get("resolved_slots",0),0)
    def test_future_label_is_unresolved_not_corrupt(self):
        with tempfile.TemporaryDirectory() as d:
            capture(d,inputs(),{},AT)
            capture(d,[],{"CRWV":{TARGET-timedelta(minutes=1):(100,101,99,101,1)}},TARGET)
            counts=score(d,AT)["counts"]
            self.assertEqual(counts["unresolved_slots"],1)
            self.assertEqual(counts.get("invalid_records",0),0)
    def test_rehashed_wrong_horizon_rejected(self):
        from ameiva_shadow_r14 import read,write_once
        with tempfile.TemporaryDirectory() as d:
            capture(d,inputs(),{},AT)
            p=next((Path(d)/"ameiva_shadow_r14"/"cases").glob("*/*.json"))
            c=read(p);p.unlink()
            c["target_at"]=(TARGET+timedelta(minutes=1)).isoformat()
            write_once(p,c)
            self.assertEqual(score(d,AT)["counts"]["invalid_records"],1)
    def test_atomic_record_no_overwrite(self):
        from ameiva_shadow_r14 import read,write_once
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"record.json"
            self.assertTrue(write_once(p,{"value":1}))
            self.assertFalse(write_once(p,{"value":2}))
            self.assertEqual(read(p),{"value":1})
            self.assertEqual(list(Path(d).iterdir()),[p])
    def test_adaptive_selection_needs_prior_mature_days(self):
        days={}
        for i in range(21):
            day=END+timedelta(days=i)
            days[day.date().isoformat()]={"complete":True,"first_freeze":day,
                "last_label":day+timedelta(hours=1),"losses":{m:.1 if m=="momentum" else .25 for m in MODELS}}
        r=adaptive_diagnostic(days)
        self.assertEqual(r["evaluated_days"],1)
        self.assertEqual(r["rows"][0]["selected"],"momentum")
        self.assertFalse(r["promotion_authorized"])
        next(iter(days.values()))["last_label"]=END+timedelta(days=30)
        self.assertEqual(adaptive_diagnostic(days)["evaluated_days"],0)
    def test_descriptive_dossier_is_not_canonical_bundle(self):
        from ameiva_autodossier_r14 import collect,read_status
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(collect(d)["canonical_bundle_created"])
            self.assertFalse((Path(d)/"ameiva_evidence_bundle.json").exists())
            self.assertEqual(read_status(d,datetime.now(timezone.utc))["status"],"DESCRIPTIVE_ONLY")
    def test_moomoo_hash_and_non_authentication(self):
        import json,hashlib
        from ameiva_moomoo_observations_r14 import read
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/"ameiva_raw";folder.mkdir()
            p=folder/"moomoo_test.jsonl"
            row={"code":"US.CRWV","received_at":AT.isoformat(),"bid":100,"ask":101,"flags":[]}
            p.write_text(json.dumps(row)+"\n",encoding="utf-8")
            manifest={"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"start_at":END.isoformat(),
                      "end_at":AT.isoformat(),"callbacks":{"US.CRWV":1},"errors":[]}
            p.with_suffix(".jsonl.manifest.json").write_text(json.dumps(manifest))
            r=read(d,AT);self.assertEqual(len(r["quotes"]),1);self.assertFalse(r["authenticated"])
            p.write_text("{}")
            self.assertEqual(read(d,AT)["status"],"INVALID_RAW_CAPTURE")
    def test_stream_opt_in_and_identity(self):
        self.assertIsNone(configuration({},AT))
        e={"AMEIVA_ENABLE_OPTION_STREAM":"1","AMEIVA_OPTION_STREAM_EXISTING_RIGHTS":"1",
           "AMEIVA_OPTION_STREAM_FEED":"opra","APCA_API_KEY_ID":"fixture","APCA_API_SECRET_KEY":"fixture",
           "AMEIVA_OPTION_STREAM_CONTRACTS":"CRWV261218C00047000"}
        self.assertEqual(configuration(e,AT),("opra",["CRWV261218C00047000"]))
        for key,value in (("AMEIVA_OPTION_STREAM_EXISTING_RIGHTS","0"),("AMEIVA_OPTION_STREAM_CONTRACTS","CRWV261215C00047000"),("AMEIVA_OPTION_STREAM_CONTRACTS","CRWV261218C00047000,CRWV261218C00047000")):
            with self.assertRaises(ValueError):configuration(dict(e,**{key:value}),AT)
if __name__=="__main__":unittest.main()
