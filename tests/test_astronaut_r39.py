import hashlib
import json
import os
import sqlite3
import tempfile
import subprocess, sys
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import astronaut_recovery_r39 as queue
import astronaut_quant_r38 as quant
import astronaut_ticker_ai as ticker
from astronaut_feeds_r34 import archive, audit_segments
from test_astronaut_r38 import fixtures, AT
from test_astronaut_r36 import cache, transport


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_exclusive(self):
        a, b = queue.ModelLock(self.root), queue.ModelLock(self.root)
        self.assertTrue(a.acquire())
        self.assertFalse(b.acquire())
        a.release()
        self.assertTrue(b.acquire())
        b.release()

    def test_orphan_fencing_and_projection(self):
        root=self.root
        keys=[("SPY","day")]
        first=queue.claim(root,keys,0)
        second=queue.claim(root,keys,10)
        with self.assertRaises(RuntimeError):
            queue.finish(root,first,AT,error="late")
        queue.finish(root,second,AT,review={"completed":AT.isoformat()})
        self.assertIsNone(queue.claim(root,keys,20))
        self.assertEqual(queue.summary(root)["recovered"],1)
        rows={}
        self.assertTrue(queue.recover(root,rows,{}))
        self.assertFalse(queue.recover(root,rows,{}))
        self.assertEqual(queue.verify(root)[0],1)
        with queue.connect(root) as db:
            db.execute("UPDATE evidence SET payload='{}'")
        db.close()
        with self.assertRaises(ValueError):
            queue.verify(root)

    def test_retry_quarantine_and_reset(self):
        keys=[("AMD","v1")]
        for seconds in (0,31,152):
            at=AT+timedelta(seconds=seconds)
            job=queue.claim(self.root,keys,at.timestamp())
            queue.finish(self.root,job,at,error="BAD_NARRATIVE")
            self.assertIsNone(queue.claim(self.root,keys,at.timestamp()+1))
        self.assertIsNone(queue.claim(self.root,keys,at.timestamp()+600))
        self.assertTrue(queue.claim(self.root,[("AMD","v2")],at.timestamp()+601))

    def test_archive_reconcile(self):
        p=self.root/"ameiva_raw"/"moomoo_test.jsonl"
        p.parent.mkdir()
        code="US.SPY261218C500000"
        row=dict(code=code,bid=1,ask=2,received_at="2023-01-01T00:00:00+00:00",observation_kind="PUSH_CALLBACK")
        raw=[row,dict(row,code="US.SPY"),dict(row,bid=2),dict(row,code="US.SPY261218P500000")]
        p.write_bytes(b"".join(json.dumps(x).encode()+b"\n" for x in raw))
        m=dict(sha256=hashlib.sha256(p.read_bytes()).hexdigest(),subscriptions={code:{"accepted":True}})
        p.with_suffix(".jsonl.manifest.json").write_text(json.dumps(m))
        self.assertEqual(archive(self.root)["discarded"],3)
        audit=audit_segments(self.root)
        self.assertEqual(audit["status"],"REPLAYED")
        self.assertEqual(audit["reasons"]["SUBSCRIPTION_UNCONFIRMED"],1)
        self.assertEqual(sum(audit["reasons"].values()),4)
        self.assertEqual(audit,audit_segments(self.root))
        self.assertFalse(audit["exchange_authenticated"])

    @patch.dict(os.environ,{"AMEIVA_ENABLE_LOCAL_LLM":"1","AMEIVA_OLLAMA_MODEL":"qwen3:4b"})
    def test_simulated_47_quant_and_inference(self):
        daily=cache()
        self.assertEqual(len(quant.SYMBOLS),47)
        for row in daily["rows"]:
            row.update(fixtures(self.root,row["symbol"]))
        def fake(path,body,timeout):
            self.assertEqual(body["keep_alive"],-1)
            ans=transport(path,body,timeout)
            obj=json.loads(ans["message"]["content"])
            obj["model_assessment"]="Synthetic integration test, no live data."
            obj["structure_assessment"]="Synthetic structure countercase."
            ans["message"]["content"]=json.dumps(obj)
            return ans
        with patch.object(quant,"read",return_value=daily),patch.object(ticker,"read",return_value=daily):
            out=quant.cycle(self.root,AT,batch=47,clock=lambda:AT)
            self.assertEqual(len(out["coverage"]["by_symbol"]),47)
            self.assertEqual(out["coverage"]["computed_by_engine"]["trend"],47)
            for i in range(47):
                t=AT+timedelta(seconds=3*i)
                result=ticker.cycle(self.root,{},{},"AFTER_HOURS",t,fake,lambda:t,require_quant=True)
                self.assertTrue(result["market_inference"],result)
                self.assertFalse(result["execution_authorized"])
            self.assertEqual(ticker.review_state(self.root,t,daily)["model_integrated_reviewed"],47)
            self.assertEqual(queue.verify(quant.folder(self.root))[0],94)

    def test_abrupt_process_exit_releases_lock(self):
        script = """from astronaut_recovery_r39 import ModelLock
from pathlib import Path
import sys, os
lock = ModelLock(Path(sys.argv[1]))
os._exit(0 if lock.acquire() else 1)
"""
        subprocess.run([sys.executable,"-c",script,str(self.root)],check=True,timeout=15)
        lock=queue.ModelLock(self.root)
        self.assertTrue(lock.acquire())
        lock.release()

    def test_partial_is_not_complete(self):
        result=quant.coverage({"AMD":{"trend":{"status":"RESEARCH"}}})
        self.assertEqual(result["complete_daily"],0)
        self.assertEqual(result["computed_by_engine"]["trend"],1)
        self.assertEqual(result["by_symbol"]["AMD"]["volatility"],"MISSING")

