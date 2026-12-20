import unittest,subprocess,sys,tempfile,json,os
from unittest.mock import patch
from pathlib import Path
import astronaut_autonomous as a
class Repair(unittest.TestCase):
    def test_child(self):
        with tempfile.TemporaryDirectory() as tmp:
            script=Path(tmp)/'server name.py'
            script.write_text('import sys,os,json;print(json.dumps([os.getpid(),sys.argv,sys.prefix,sys.path]))')
            with patch.object(sys,'platform','win32'),patch.object(sys,'prefix','isolated'):
                cmd=a.backend_command(script)
            p=subprocess.Popen(cmd+['--port','8766'],stdout=subprocess.PIPE,text=True)
            result=json.loads(p.communicate(timeout=10)[0])
            self.assertEqual(result,[p.pid,[str(script),'--port','8766'],'isolated',sys.path])
    def test_strict(self):
        h=dict(service='ameiva-terminal',desk_revision=a.DESK_REVISION,process_id=41,research_only=True,execution_authorized=False)
        self.assertTrue(a.matches(h,41))
        self.assertFalse(a.matches(h,42))
        self.assertFalse(a.matches(dict(h,execution_authorized=True),41))
    def test_share(self):
        with tempfile.TemporaryDirectory() as tmp:
            replace=os.replace
            calls=[]
            def busy(*args):
                calls.append(1)
                if len(calls)<3:raise PermissionError()
                replace(*args)
            with patch.object(os,'replace',busy):
                a.status_write(tmp,state='RUNNING')
            self.assertEqual(len(calls),3)
