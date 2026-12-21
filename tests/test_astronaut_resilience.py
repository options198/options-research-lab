import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import astronaut_autonomous as watch
import astronaut_gateway as gateway
import astronaut_boot as boot


class Sessions(unittest.TestCase):
    def test_verified_boolean_only_and_cleanup(self):
        for code, value, ok in [(0, True, True), (1, True, False), (0, 1, False), (0, False, False)]:
            factory = Mock()
            factory.return_value.get_global_state.return_value = code, {"qot_logined":value}
            self.assertIs(gateway.inspect_session(factory), ok)
            factory.return_value.close.assert_called_once()

    def test_timeout_cannot_claim_login(self):
        with patch.object(gateway.socket, "create_connection"), patch.object(subprocess, "run") as run:
            run.side_effect = subprocess.TimeoutExpired("sdk", 18, output=b"Login failed")
            self.assertEqual(gateway.check(), "LOGIN_FAILED")
            self.assertEqual(run.call_args.kwargs["timeout"], 18)
            run.side_effect = None
            run.return_value = subprocess.CompletedProcess([], 0, stdout=b"")
            self.assertEqual(gateway.check(), "PROBE_ERROR")

    def test_no_gateway(self):
        with patch.object(gateway.socket, "create_connection", side_effect=ConnectionRefusedError), patch.object(subprocess, "run") as run:
            self.assertEqual(gateway.check(), "OPEND_UNREACHABLE")
            run.assert_not_called()

    def test_shared_cooldown_recovery_and_expiry(self):
        t = [0]
        probe = Mock(side_effect=["LOGIN_FAILED","LOGIN_TIMEOUT","QUOTE_LOGIN_OK","LOGIN_FAILED"])
        gate = gateway.Gateway(probe, lambda:t[0])
        job = Mock()
        for tick in range(90):
            t[0] = tick
            gate.poll()
            gate.guard(job)()
        self.assertEqual(probe.call_count, 2)
        job.assert_not_called()
        t[0] = 90
        gate.poll()
        gate.guard(job)()
        job.assert_called_once()
        t[0] = 180
        self.assertEqual(gate.guard(job)()["status"], "SESSION_CHECK_EXPIRED")
        self.assertEqual(gate.poll()["retry_seconds"], 30)
        job.assert_called_once()

    def test_quote_gate_separate_from_backend(self):
        with tempfile.TemporaryDirectory() as root:
            s = dict(state="RUNNING",child_pid=20,port=8779,revision=watch.DESK_REVISION,
                     execution_authorized=False,reported_at=watch.utc())
            Path(root,"astronaut_autonomous_status.json").write_text(json.dumps(s))
            pulse = dict(service="ameiva-terminal",desk_revision=watch.DESK_REVISION,
                         process_id=20,research_only=True,execution_authorized=False)
            self.assertTrue(boot.ready(root,lambda url:pulse))
            self.assertIsNone(boot.ready(root,lambda url:pulse,require_quotes=True))
            pulse["opend"] = {"status":"QUOTE_LOGIN_OK"}
            self.assertTrue(boot.ready(root,lambda url:pulse,require_quotes=True))
            pulse["process_id"] = 21
            self.assertIsNone(boot.ready(root,lambda url:pulse,require_quotes=True))


class Supervisor(unittest.TestCase):
    def test_transient_misses_and_locked_file(self):
        with tempfile.TemporaryDirectory() as root:
            child = Mock(pid=25)
            child.poll.return_value = None
            good = dict(service="ameiva-terminal",desk_revision=watch.DESK_REVISION,
                        process_id=25,research_only=True,execution_authorized=False)
            signals = iter([good]+[{}]*8+[good]+[{}]*9)
            events = []
            def publish(path, **event):
                events.append(event["state"])
                if len(events)==2:
                    raise PermissionError()
            watch.supervise(root,root,popen=lambda *a,**k:child,probe_fn=lambda p:next(signals),
                            occupied=lambda:False,select=lambda:8766,sleep=lambda n:None,
                            status=publish,max_cycles=1,max_failures=9)
            self.assertEqual(events.count("RUNNING"),2)
            self.assertEqual(events.count("DEGRADED_HEARTBEAT"),17)
            self.assertIn("HEARTBEAT_TIMEOUT", Path(root,"astronaut_terminal.log").read_text())
            child.terminate.assert_called_once()

    def test_real_exit_logged(self):
        with tempfile.TemporaryDirectory() as root:
            child=Mock(pid=21)
            child.poll.return_value=7
            watch.supervise(root,root,popen=lambda *a,**k:child,occupied=lambda:False,
                            select=lambda:8766,max_cycles=1)
            self.assertIn("7 PROCESS_EXIT",Path(root,"astronaut_terminal.log").read_text())
            child.terminate.assert_not_called()


class Continuity(unittest.TestCase):
    def test_miss_and_replacement_reset_measurement(self):
        import update_r46 as update
        t=[0]
        def sleep(n):
            t[0]+=n
        def ready(fetch):
            if t[0]==30:
                return None
            fetch("local")
            return "desk"
        def pulse(url,timeout):
            return dict(process_id=3 if t[0]<70 else 4,local_qwen_enabled=True,
                        worker_initialization={"phase":"WORKERS_REGISTERED"})
        with patch.object(update,"local_json",pulse):
            _,p=update.stable(Mock(ready=ready),lambda:t[0],sleep)
        self.assertEqual((p["process_id"],t[0]),(4,370))

    def test_no_false_success_during_outage(self):
        import update_r46 as update
        t=[0]
        def sleep(n):
            t[0]+=n
        with self.assertRaises(RuntimeError):
            update.stable(Mock(ready=lambda fetch:None),lambda:t[0],sleep)
        self.assertEqual(t[0],600)
