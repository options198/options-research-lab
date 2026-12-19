import unittest,os
from unittest.mock import patch
from astronaut_brief_r33 import *
class Brief(unittest.TestCase):
    def test_gates(self):
        now=datetime.now(timezone.utc)
        self.assertFalse(run({},'CLOSED',now)['market_inference'])
        with patch.dict(os.environ,AMEIVA_ENABLE_LOCAL_LLM='1'):
            for ref,ok in [('daily_QQQ',True),('fiction',False)]:
                def fake(path,body,timeout):
                    self.assertEqual(path,'/api/chat')
                    return dict(done=True,message=dict(content=json.dumps(dict(sources=[ref],interpretation='sample trend',countercase='sample alternative',missing_evidence='no quotes'))))
                r=run({'daily_QQQ':{'close':1}},'CLOSED',now,fake)
                self.assertEqual(r['market_inference'],ok)
                self.assertFalse(r['execution_authorized'])
    def test_closed(self):
        self.assertFalse(evidence('.',datetime.now(timezone.utc),'CLOSED',{'rows':[{'fresh':True}]},{},{},{}))
