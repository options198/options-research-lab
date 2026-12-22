"""Local single-owner generation and durable ticker queue. No execution path."""
from contextlib import closing
from pathlib import Path
import hashlib
import json
import os
import sqlite3
import threading
import uuid


class ModelLock:
    """OS releases the byte lock on process exit, including an unclean stop."""
    def __init__(self, directory=None):
        self.directory = directory
        self.thread = threading.Lock()

    def acquire(self, blocking=False):
        if not self.thread.acquire(blocking=blocking):
            return False
        try:
            path = self.directory or Path.home() / "AstronautData"
            path.mkdir(parents=True, exist_ok=True)
            self.handle = (path / "ollama.lock").open("a+b")
            self.handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            self.release()
            return False

    def release(self):
        try:
            if hasattr(self, "handle"):
                self.handle.close()
        finally:
            self.thread.release()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                     separators=(",", ":"), default=str).encode()).hexdigest()


def connect(directory):
    directory.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(directory / "r39.sqlite", timeout=3)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS queue(
        symbol TEXT PRIMARY KEY, basis TEXT, state TEXT, tries INTEGER,
        due REAL, owner TEXT, error TEXT, recovered INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS latest(symbol TEXT PRIMARY KEY, review TEXT);
    CREATE TABLE IF NOT EXISTS evidence(
        seq INTEGER PRIMARY KEY, kind TEXT, observed TEXT, payload TEXT,
        previous TEXT, hash TEXT UNIQUE, UNIQUE(kind,payload));
    """)
    return db


def append(db, kind, observed, record):
    payload = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
    previous = db.execute("SELECT hash FROM evidence ORDER BY seq DESC LIMIT 1").fetchone()
    parent = previous[0] if previous else ""
    db.execute("INSERT OR IGNORE INTO evidence(kind,observed,payload,previous,hash) VALUES(?,?,?,?,?)",
               (kind, observed, payload, parent, digest([parent, kind, observed, payload])))


def freeze(directory, model):
    with closing(connect(directory)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        append(db, "daily_model", model["computed_at"], model)


def claim(directory, candidates, at):
    """Called only by the OS lock owner. A previous RUNNING row is orphaned."""
    token = uuid.uuid4().hex
    with closing(connect(directory)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""UPDATE queue SET state=CASE WHEN tries>=3 THEN 'QUARANTINED'
                      ELSE 'RETRY' END, recovered=recovered+1,owner=NULL,
                      error='INTERRUPTED',due=? WHERE state='RUNNING'""", (at,))
        eligible = []
        for symbol, basis in candidates:
            db.execute("""INSERT INTO queue(symbol,basis,state,tries,due) VALUES(?,?,'READY',0,0)
                ON CONFLICT(symbol) DO UPDATE SET basis=excluded.basis,state='READY',
                tries=0,due=0,error=NULL WHERE queue.basis<>excluded.basis""", (symbol, basis))
            state, due = db.execute("SELECT state,due FROM queue WHERE symbol=?", (symbol,)).fetchone()
            if state in ("READY", "RETRY") and due <= at:
                eligible.append(symbol)
        if eligible:
            symbol = eligible[0]
            db.execute("UPDATE queue SET state='RUNNING',owner=?,tries=tries+1 WHERE symbol=?",
                       (token, symbol))
            return symbol, token


def finish(directory, job, observed, review=None, error=None):
    with closing(connect(directory)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT tries FROM queue WHERE symbol=? AND owner=? AND state='RUNNING'", job).fetchone()
        if not row:
            raise RuntimeError("lost queue ownership")
        if review is not None:
            append(db, "qwen_review", observed.isoformat(), review)
            db.execute("INSERT OR REPLACE INTO latest VALUES(?,?)",
                       (job[0], json.dumps(review,allow_nan=False)))
            state, due = "DONE", 0
        else:
            state = "QUARANTINED" if row[0] >= 3 else "RETRY"
            due = observed.timestamp() + (30 if row[0] == 1 else 120)
        db.execute("UPDATE queue SET state=?,due=?,error=?,owner=NULL WHERE symbol=?",
                   (state, due, error, job[0]))


def summary(directory):
    path = directory / "r39.sqlite"
    if not path.exists():
        return {"state": "WAITING"}
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=.2)) as db:
            return {"states": dict(db.execute("SELECT state,count(*) FROM queue GROUP BY state")),
                    "recovered": db.execute("SELECT coalesce(sum(recovered),0) FROM queue").fetchone()[0],
                    "errors": dict(db.execute("SELECT symbol,error FROM queue WHERE error IS NOT NULL")),
                    "chain_tip": db.execute("SELECT seq,hash FROM evidence ORDER BY seq DESC LIMIT 1").fetchone(),
                    "independently_verified": False}
    except sqlite3.Error:
        return {"state": "UNAVAILABLE"}


def verify(directory):
    path = directory / "r39.sqlite"
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        parent, count = "", 0
        for kind, observed, payload, previous, current in db.execute(
                "SELECT kind,observed,payload,previous,hash FROM evidence ORDER BY seq"):
            if parent != previous or digest([parent, kind, observed, payload]) != current:
                raise ValueError("evidence chain mismatch")
            parent, count = current, count + 1
        return count, parent

def recover(directory, reviews, attempts):
    """Rebuild JSON projection after a crash between commit and atomic replacement."""
    changed = False
    with closing(connect(directory)) as db:
        for symbol, payload in db.execute("SELECT symbol,review FROM latest"):
            review = json.loads(payload)
            if reviews.get(symbol, {}).get("completed", "") < review["completed"]:
                reviews[symbol] = review
                attempts[symbol] = {"at":review["completed"], "status":"COMPLETED"}
                changed = True
    return changed


if __name__ == "__main__":
    # Stdlib-only local verifier. Never emit dossier content or credentials.
    from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    directory = Path.home() / "AstronautData" / "research_cache"
    report = {"local_journal": summary(directory)}
    if "--replay" in __import__("sys").argv:
        from astronaut_shadow_r45 import replay
        report["replay"]=replay(Path.home())
    if (directory / "r39.sqlite").exists():
        report["verified_local_chain"] = verify(directory)
    if "--journal-only" in __import__("sys").argv:
        print(json.dumps(report, indent=2), flush=True)
        if report.get("replay", {}).get("status") == "MISMATCH":
            raise SystemExit("Research audit failed")
        raise SystemExit(0)
    status = json.loads((Path.home()/"astronaut_autonomous_status.json").read_text(encoding="utf8"))
    port = int(status["port"])
    if not 1 <= port <= 65535:
        raise SystemExit("Invalid service port")
    opener = build_opener(ProxyHandler({}), NoRedirect())
    def get(endpoint):
        with opener.open(f"http://127.0.0.1:{port}/api/{endpoint}", timeout=20) as response:
            return json.load(response)
    pulse = get("pulse")
    if (pulse.get("desk_revision") != "R46-ADAPTIVE-RESEARCH" or
            pulse.get("process_id") != status.get("child_pid") or
            pulse.get("execution_authorized") is not False):
        raise SystemExit("Owned R46 backend not verified")
    feed = get("feed-check")
    coverage = feed["ticker_ai_coverage"]
    report.update(revision=pulse["desk_revision"],asof=feed["asof"],
                  daily=feed["free_research"].get("covered"),
                  models=feed["quant_models"]["coverage"]["computed_by_engine"],
                  complete_daily=feed["quant_models"]["coverage"]["complete_daily"],
                  expected=coverage["expected"], model_backed=coverage["model_integrated_reviewed"],
                  fresh_dual=coverage["fresh_dual_reviewed"],
                  learning=feed.get("quant_ledger",{}).get("learning"),
                  event_ingest=feed.get("event_ingest"),
                  stream=feed.get("stream_state"), shadow=feed.get("shadow_r45"),
                  archive=feed.get("archive_audit_r39",{}).get("result"),
                  decision=feed["decision"],execution_authorized=feed["execution_authorized"])
    print(json.dumps(report, indent=2))
    if report.get("replay",{}).get("status")=="MISMATCH" or report["execution_authorized"] is not False:
        raise SystemExit("Research audit failed")
