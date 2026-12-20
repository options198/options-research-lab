import threading,unittest
from unittest.mock import patch,Mock
import launch_astronaut as a


class Launch(unittest.TestCase):
    def setUp(self):
        self.digest="1"*64
        self.lock=threading.Lock()
        self.model=dict(name=a.MODEL,digest=self.digest)
        self.reply=dict(model=a.MODEL,done=True,eval_count=2,message=dict(content="READY"))
        self.feed=dict(decision="PASS",execution_authorized=False,free_research={"covered":47},
            ticker_ai_coverage=dict(expected=47,model_integrated_reviewed=47,
                symbols={str(i):{"current_model_integrated":True} for i in range(47)}))

    def test_loaded_identity(self):
        self.assertEqual(a.installed_digest(dict(models=[self.model])),self.digest)
        with self.assertRaises(RuntimeError):
            a.installed_digest({"models":[]})
        fetch=Mock(side_effect=[self.reply,dict(models=[self.model])])
        self.assertTrue(a.verify_ai(self.digest,self.lock,fetch))
        self.assertEqual(fetch.call_args_list[0].args[1]["keep_alive"],-1)

    def test_wrong_model_or_reply(self):
        for reply,models in [(self.reply,[]),(dict(self.reply,done=False),[self.model]),
                            (dict(self.reply,eval_count=0),[self.model]),
                            (dict(self.reply,message={"content":"invented"}),[self.model])]:
            with self.assertRaises(RuntimeError):
                a.verify_ai(self.digest,self.lock,Mock(side_effect=[reply,dict(models=models)]))
            self.assertFalse(self.lock.locked())

    def test_busy_does_not_submit(self):
        with self.lock:
            fetch=Mock()
            self.assertFalse(a.verify_ai(self.digest,self.lock,fetch))
            fetch.assert_not_called()

    def test_coverage(self):
        self.assertEqual(a.snapshot(self.feed)["model_backed"],47)
        with self.assertRaises(RuntimeError):
            a.snapshot(dict(self.feed,execution_authorized=True))
        self.feed["ticker_ai_coverage"]["symbols"]["1"]["current_model_integrated"]=False
        with self.assertRaises(ValueError):
            a.snapshot(self.feed)

    def test_wait_for_real_counts(self):
        from copy import deepcopy
        partial=deepcopy(self.feed)
        partial["ticker_ai_coverage"]["symbols"]["0"]["current_model_integrated"]=False
        partial["ticker_ai_coverage"]["model_integrated_reviewed"]=46
        with patch("builtins.print"),patch.object(a,"request",side_effect=[partial,self.feed]),patch.object(a,"resident",return_value=True),patch.object(a,"verify_ai",return_value=True),patch.object(a.time,"sleep") as sleep:
            self.assertEqual(a.watch(Mock(ready=lambda:"http://127.0.0.1:8766"),self.digest,self.lock),0)
            sleep.assert_called_once()
