"""Run the pinned in-place updater, then verify the existing local AI and watch coverage."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.request import Request, ProxyHandler, HTTPRedirectHandler, build_opener

MODEL = "qwen3:4b-instruct"
OLLAMA = "http://127.0.0.1:11434"
ROOT = Path.cwd()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(url, body=None, timeout=12):
    data = json.dumps(body).encode() if body is not None else None
    req = Request(url, data, {"Content-Type": "application/json"})
    with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=timeout) as res:
        raw = res.read(4000001)
    if len(raw)>4000000:
        raise ValueError("Oversize diagnostic response")
    return json.loads(raw)


def installed_digest(tags):
    for m in tags.get("models", []):
        if m.get("name")==MODEL and re.fullmatch("[0-9a-f]{64}",m.get("digest","")):
            return m["digest"]
    raise RuntimeError("Required local Qwen tag missing or unavailable. No model downloaded.")


def resident(digest, fetch=request):
    return any(m.get("name")==MODEL and m.get("digest")==digest
               for m in fetch(OLLAMA+"/api/ps").get("models",[]))


def verify_ai(digest, lock, fetch=request):
    if not lock.acquire(blocking=False):
        return False
    try:
        # Use the ticker context. Short isolated check, never counted as a ticker review.
        body={"model":MODEL,"messages":[{"role":"user","content":"Reply with only READY."}],
              "think":False,"stream":False,"keep_alive":-1,
              "options":{"num_ctx":8192,"num_predict":16,"temperature":0}}
        result=fetch(OLLAMA+"/api/chat",body,300)
        if (result.get("model")!=MODEL or result.get("done") is not True
                or result.get("done_reason")=="length" or type(result.get("eval_count"))!=int
                or result["eval_count"]<=0 or result.get("message",{}).get("content","").strip()!="READY"):
            raise RuntimeError("Qwen did not pass the short generation check")
        if not resident(digest,fetch):
            raise RuntimeError("Loaded model digest was not confirmed")
        return True
    finally:
        lock.release()


def snapshot(feed):
    if feed.get("decision")!="PASS" or feed.get("execution_authorized") is not False:
        raise RuntimeError("Research-only state unconfirmed")
    reviews=feed.get("ticker_ai_coverage",{})
    symbols=reviews.get("symbols",{})
    confirmed=sum(v.get("current_model_integrated") is True for v in symbols.values())
    expected=reviews.get("expected")
    count=reviews.get("model_integrated_reviewed")
    if expected!=47 or len(symbols)!=47 or count!=confirmed:
        raise ValueError("Incomplete or inconsistent 47-symbol coverage counters")
    quant=feed.get("quant_models",{}).get("coverage",{})
    return dict(daily=feed.get("free_research",{}).get("covered"),
                complete_daily=quant.get("complete_daily"),model_backed=count,
                fresh_dual=reviews.get("fresh_dual_reviewed"),
                worker=feed.get("ticker_worker",{}).get("state"),
                errors=feed.get("recovery_r39",{}).get("errors",{}),
                earnings=feed.get("event_ingest"),options_stream=feed.get("stream_state"),
                option_authentication=feed.get("options",{}).get("exchange_authenticated"),
                learning=feed.get("quant_ledger",{}).get("learning",{}).get("frozen",0))


def watch(boot,digest,lock):
    print("Watching up to 3 hours. Ctrl+C stops only this monitor.",flush=True)
    deadline=time.monotonic()+10800
    health_deadline=time.monotonic()+600
    verified=False
    failures=0
    while time.monotonic()<deadline:
        try:
            base=boot.ready()
            if not base:
                raise ValueError("Waiting for owned backend heartbeat")
            feed=request(base+"/api/feed-check",timeout=20)
            state=snapshot(feed)
            loaded=resident(digest)
            if not loaded:
                verified=False
            if not verified:
                verified=verify_ai(digest,lock)
                if verified:
                    loaded=True
                    print("QWEN LOADED - model identity and generation verified. Desk "+base)
            print(time.strftime("%H:%M:%S"),"AI checked" if verified else "AI busy / unconfirmed",
                  json.dumps(state,sort_keys=True),flush=True)
            if verified and state["daily"]==47 and state["model_backed"]==47 and loaded:
                print("47 model-backed daily reviews. Live evidence and independent validation are separate.")
                return 0
            if not verified and time.monotonic()>health_deadline:
                print("Model check incomplete. Worker may still be processing a request.")
                return 2
            if verified:
                health_deadline=time.monotonic()+600
            failures=0
        except (OSError,ValueError) as exc:
            failures+=1
            print("Diagnostic retry",failures,type(exc).__name__,str(exc)[:180],flush=True)
            if failures>=5:
                return 2
        time.sleep(20 if verified else 2)
    print("Monitoring window ended with incomplete coverage. Check the worker and missing inputs.")
    return 2


def main(target):
    if sys.platform!="win32" or not re.fullmatch("[0-9a-f]{40}",target):
        raise SystemExit("Windows and pinned revision required")
    def git(*args):
        return subprocess.check_output(["git",*args],cwd=ROOT)
    if git("status","--porcelain","--untracked-files=no").strip():
        raise SystemExit("Tracked edits detected. Checkout unchanged.")
    subprocess.run(["git","merge-base","--is-ancestor","HEAD",target],check=True)
    src=git("show",target+":update_r46.py")
    env={"__name__":"pinned_updater"}
    exec(compile(src,"update_r46.py","exec"),env)
    env["DATA"].mkdir(exist_ok=True)
    os.environ["AMEIVA_OLLAMA_MODEL"]=MODEL
    print("Checking local Ollama before changing the checkout.",flush=True)
    digest=installed_digest(env["try_ollama"]())
    result=env["main"](target)
    if result:
        return result
    if git("rev-parse","HEAD").decode().strip()!=target:
        raise SystemExit("Checkout changed during launch")
    import astronaut_boot as boot
    from astronaut_recovery_r39 import ModelLock
    try:
        return watch(boot,digest,ModelLock())
    except KeyboardInterrupt:
        print("Monitor closed. No stop request sent to Astronaut.")
        return 0


if __name__=="__main__":
    raise SystemExit(main(sys.argv[1]))
