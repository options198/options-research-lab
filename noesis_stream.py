"""NOESIS stream R1: read-only market capture and shadow signals.
No order endpoints, credentials in logs, or executable fills.
"""
import asyncio
import hashlib
import json
import math
import os
import sqlite3
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

UTC = timezone.utc
CT = ZoneInfo("America/Chicago")
STOCKS = ("AMD", "TSLA", "NVDA", "MU", "QQQ")
CANDIDATES = {
    "AMD": ("AMD261218C00430000", "C", 427, 425),
    "TSLA": ("TSLA261218C00375000", "C", 379.02, 375),
    "NVDA": ("NVDA261218P00120000", "P", 119.11, 121),
    "MU": ("MU261218C00780000", "C", 780, 770),
    "QQQ": ("QQQ261218P00630000", "P", 630, 633),
}
SESSION = "2026-12-16"


def utcnow():
    return datetime.now(UTC)


def timestamp(value):
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timezone required")
    return dt.astimezone(UTC)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str, allow_nan=False)


class Ledger:
    def __init__(self, path, *, legacy_signals=True):
        self.legacy_signals=legacy_signals
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS events(
          seq INTEGER PRIMARY KEY, fingerprint TEXT UNIQUE NOT NULL,
          feed TEXT NOT NULL, received TEXT NOT NULL, exchange_at TEXT NOT NULL,
          symbol TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS event_lookup ON events(feed,symbol,kind,seq);
        CREATE TABLE IF NOT EXISTS health(
          seq INTEGER PRIMARY KEY, at TEXT NOT NULL, feed TEXT NOT NULL, state TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS signals(
          seq INTEGER PRIMARY KEY, event_seq INTEGER NOT NULL,
          symbol TEXT NOT NULL, contract TEXT NOT NULL, status TEXT NOT NULL,
          detail TEXT NOT NULL, UNIQUE(event_seq,symbol));
        """)
        # Restart is a data gap, never silently treated as continuity.
        self.connected = {}
        self.started = {}
        self.ready = {}

    def health(self, feed, state, now=None):
        now = timestamp(now or utcnow())
        self.connected[feed] = state == "subscribed"
        if state == "subscribed":
            self.started[feed] = now
        else:
            self.started.pop(feed, None)
        with self.db:
            self.db.execute("INSERT INTO health(at,feed,state) VALUES(?,?,?)",
                            (now.isoformat(), feed, state))

    def record(self, feed, event, received=None):
        received = timestamp(received or utcnow())
        kind, symbol = event.get("T"), event.get("S")
        if kind not in ("t", "q", "b", "u", "c", "x") or not symbol or not event.get("t"):
            return None
        exchange = timestamp(event["t"])
        raw = canonical(event)
        fingerprint = hashlib.sha256((feed + ":" + raw).encode()).hexdigest()
        with self.db:
            cur = self.db.execute(
                "INSERT OR IGNORE INTO events(fingerprint,feed,received,exchange_at,symbol,kind,payload) VALUES(?,?,?,?,?,?,?)",
                (fingerprint, feed, received.isoformat(), exchange.isoformat(), symbol, kind, raw))
            if not cur.rowcount:
                return None
            seq = cur.lastrowid
            # Evaluate only completed vendor minute bars; every trade/quote is still recorded.
            if self.legacy_signals and kind == "b" and symbol in CANDIDATES and feed in ("iex", "sip"):
                self.evaluate(seq, symbol, feed, received, exchange)
        return seq

    def evaluate(self, seq, symbol, feed, received, exchange):
        contract, side, trigger, invalidation = CANDIDATES[symbol]
        local = received.astimezone(CT)
        minute = local.hour * 60 + local.minute
        if local.date().isoformat() != SESSION or not 530 <= minute <= 810:
            return
        if not self.connected.get(feed):
            return
        start = local.replace(hour=8, minute=30, second=0, microsecond=0)
        if self.started.get(feed, received) > start:
            # Missing any opening-session segment blocks signals for this session.
            return
        if (received - exchange).total_seconds() not in range(60, 121):
            # Floats with fractions are handled by the explicit bound below.
            if not 60 <= (received - exchange).total_seconds() <= 120:
                return
        if exchange.second or exchange.microsecond or exchange.minute % 5 != 4:
            return
        rows = self.db.execute(
            "SELECT exchange_at,payload FROM events WHERE feed=? AND symbol=? AND kind='b' AND seq<=? AND exchange_at>=? AND exchange_at<=? ORDER BY exchange_at,seq",
            (feed, symbol, seq, start.astimezone(UTC).isoformat(), exchange.isoformat())).fetchall()
        # Multiple different bars at one timestamp are ambiguous; no signal.
        bars = {}
        for at, raw in rows:
            if at in bars:
                return
            bars[at] = json.loads(raw)
        expected = int((exchange - start).total_seconds() // 60) + 1
        if expected < 20 or len(bars) != expected:
            return
        from datetime import timedelta
        keys = [(start.astimezone(UTC) + timedelta(minutes=i)).isoformat() for i in range(expected)]
        if any(k not in bars for k in keys):
            return
        values = [bars[k] for k in keys]
        try:
            high = max(float(b["h"]) for b in values[:15])
            low = min(float(b["l"]) for b in values[:15])
            close = float(values[-1]["c"])
            volume = sum(float(b["v"]) for b in values)
            vwap = sum(float(b["vw"]) * float(b["v"]) for b in values) / volume
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            return
        if not all(math.isfinite(x) and x > 0 for x in (high, low, close, volume, vwap)):
            return
        qualifies = (close > max(trigger, high, vwap) if side == "C"
                     else close < min(trigger, low, vwap))
        # This is a structural candidate only, not the full frozen experiment:
        # no verified retest, relative strength, news, liquidity or fills yet.
        detail = dict(close=close, vwap=vwap, range_high=high, range_low=low,
                      invalidation=invalidation, feed=feed, received=received.isoformat(),
                      bar_start=exchange.isoformat(), missing=["retest", "sector", "news", "execution"])
        self.db.execute("INSERT INTO signals(event_seq,symbol,contract,status,detail) VALUES(?,?,?,?,?)",
                        (seq, symbol, contract, "SIGNAL_ONLY" if qualifies else "PASS", canonical(detail)))


async def stream(ledger, feed, key, secret, *, contract_ids=None):
    import websockets
    import msgpack
    options = feed in ("indicative", "opra")
    url = ("wss://stream.data.alpaca.markets/v1beta1/" if options
           else "wss://stream.data.alpaca.markets/v2/") + feed
    selected=list(contract_ids) if contract_ids is not None else [c[0] for c in CANDIDATES.values()]
    subscription = ({"action": "subscribe", "quotes": selected,
                     "trades": selected} if options
                    else {"action": "subscribe", "trades": list(STOCKS), "quotes": list(STOCKS),
                          "bars": list(STOCKS), "updatedBars": list(STOCKS)})
    encode = msgpack.packb if options else json.dumps
    delay = 1
    while True:
        try:
            ledger.health(feed, "connecting")
            async with websockets.connect(url, additional_headers={"Content-Type": "application/msgpack"} if options else {},
                                          ping_interval=20, ping_timeout=20, max_size=8*1024*1024) as ws:
                await ws.send(encode({"action": "auth", "key": key, "secret": secret}))
                authenticated = False
                subscribed = False
                while True:
                    raw = await asyncio.wait_for(ws.recv(), timeout=90)
                    received = utcnow()
                    batch = msgpack.unpackb(raw, raw=False, timestamp=3) if options else json.loads(raw)
                    for event in batch:
                        kind = event.get("T")
                        if kind == "error":
                            raise RuntimeError("vendor error")
                        if kind == "success" and event.get("msg") == "authenticated" and not authenticated:
                            authenticated = True
                            await ws.send(encode(subscription))
                        elif kind == "subscription":
                            expected = {k: set(v) for k, v in subscription.items() if k != "action"}
                            if not authenticated or any(not v <= set(event.get(k, [])) for k,v in expected.items()):
                                raise RuntimeError("incomplete subscription")
                            subscribed = True
                            ledger.health(feed, "subscribed", received)
                            delay = 1
                        elif subscribed:
                            if options and event.get("S") not in selected:continue
                            ledger.record(feed, event, received)
        except asyncio.CancelledError:
            ledger.health(feed, "stopped")
            raise
        except Exception as exc:
            # Do not log vendor payloads or exception strings that could contain secrets.
            ledger.health(feed, "disconnected:" + type(exc).__name__)
            await asyncio.sleep(delay)
            delay = min(60, delay * 2)


async def main():
    key = os.environ["APCA_API_KEY_ID"]
    secret = os.environ["APCA_API_SECRET_KEY"]
    equity = os.getenv("NOESIS_EQUITY_FEED", "iex")
    option = os.getenv("NOESIS_OPTION_FEED", "indicative")
    if equity not in ("iex", "sip") or option not in ("indicative", "opra"):
        raise ValueError("invalid feed")
    if (equity == "sip" or option == "opra") and os.getenv("NOESIS_EXISTING_ENTITLEMENT") != "yes":
        raise ValueError("explicit existing entitlement required")
    ledger = Ledger(os.getenv("NOESIS_LEDGER", "noesis_stream.sqlite3"))
    try:
        await asyncio.gather(stream(ledger, equity, key, secret), stream(ledger, option, key, secret))
    finally:
        ledger.db.close()


if __name__ == "__main__":
    asyncio.run(main())
