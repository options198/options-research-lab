"""Read-only OpenD session check. No credentials, subscriptions or orders."""
from pathlib import Path
import socket
import subprocess
import time


def inspect_session(factory):
    ctx = factory(host="127.0.0.1", port=11111)
    try:
        code, state = ctx.get_global_state()
        return code == 0 and isinstance(state, dict) and state.get("qot_logined") is True
    finally:
        ctx.close()


def check():
    from astronaut_autonomous import backend_command
    try:
        with socket.create_connection(("127.0.0.1", 11111), timeout=2):
            pass
    except OSError:
        return "OPEND_UNREACHABLE"
    # Some SDK versions retry inside the constructor. Bound the entire process,
    # including SDK shutdown. Do not log account data or raw SDK output.
    try:
        result = subprocess.run(backend_command(Path(__file__).resolve()),
                                timeout=18, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except subprocess.TimeoutExpired as exc:
        return "LOGIN_FAILED" if b"login failed" in (exc.stdout or b"").lower() else "LOGIN_TIMEOUT"
    except OSError:
        return "PROBE_UNAVAILABLE"
    if result.returncode == 0 and b"ASTRONAUT_QUOTE_OK" in result.stdout.splitlines():
        return "QUOTE_LOGIN_OK"
    if b"login failed" in result.stdout.lower():
        return "LOGIN_FAILED"
    return "QUOTE_LOGIN_NOT_READY" if result.returncode == 3 else "PROBE_ERROR"


class Gateway:
    """One background poller. All other workers read an expiring result."""
    def __init__(self, probe=check, clock=time.monotonic):
        self.probe, self.clock = probe, clock
        self.record = ("WAITING_FOR_CHECK", 0, 0, 0)

    def poll(self):
        _, _, due, failures = self.record
        if self.clock() >= due:
            try:
                state = self.probe()
            except Exception:
                state = "PROBE_ERROR"
            now = self.clock()
            failures = 0 if state == "QUOTE_LOGIN_OK" else min(5, failures + 1)
            delay = 60 if not failures else min(300, 30 * 2**(failures - 1))
            self.record = (state, now, now + delay, failures)
        return self.status()

    def status(self):
        state, checked, due, failures = self.record
        now = self.clock()
        if state == "QUOTE_LOGIN_OK" and now - checked >= 90:
            state = "SESSION_CHECK_EXPIRED"
        return dict(status=state, retry_seconds=max(0, int(due - now)),
                    failures=failures, execution_authorized=False)

    def guard(self, job):
        def run():
            value = self.status()
            if value["status"] != "QUOTE_LOGIN_OK":
                return value
            return job()
        return run


if __name__ == "__main__":
    from moomoo import OpenQuoteContext
    if not inspect_session(OpenQuoteContext):
        raise SystemExit(3)
    print("ASTRONAUT_QUOTE_OK", flush=True)
