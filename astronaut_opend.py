"""Read-only OpenD companion. Local HTML report, no socket listener or orders."""
import html
import math
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import webbrowser
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
STOCKS = ["US." + s for s in ("QQQ", "SPY", "AMD", "COIN", "SMH")]
OPTIONS = ["US.QQQ261224P674000", "US.COIN261224C100000", "US.AMD261224P495000"]
REPORT = Path.home() / "Astronaut-OpenD.html"


def login(ctx):
    ret, state = ctx.get_global_state()
    if ret != 0 or not isinstance(state, dict) or state.get("qot_logined") is not True:
        raise ConnectionError("Sign in to OpenD and complete quote authentication")


def age(value, now):
    stamp = datetime.fromisoformat(str(value))
    if not stamp.tzinfo:
        stamp = stamp.replace(tzinfo=NY)
    delta = now.timestamp() - stamp.timestamp()
    if delta < 0:
        raise ValueError("future timestamp")
    return delta


def price(value):
    p = float(value)
    if not math.isfinite(p) or p <= 0:
        raise ValueError("bad price")
    return p


def book(data, code, now):
    if data["code"] != code:
        raise ValueError("contract mismatch")
    bid, ask = [price(data[k][0][0]) for k in ("Bid", "Ask")]
    if ask < bid or any(price(data[k][0][1]) < 1 for k in ("Bid", "Ask")):
        raise ValueError("invalid spread")
    ages = [age(data["svr_recv_time_" + side], now) for side in ("bid", "ask")]
    if max(ages) > 15:
        return "STALE book (oldest side %.1fs)" % max(ages)
    return "bid $%.2f x %s / ask $%.2f x %s | ages %.1fs / %.1fs" % (
        bid, data["Bid"][0][1], ask, data["Ask"][0][1], *ages)


def chart(rows, code, now):
    if not rows or any(r["code"] != code for r in rows):
        raise ValueError("missing or wrong bars")
    times = [age(r["time_key"], now) for r in rows]
    if any(a <= b for a, b in zip(times, times[1:])):
        raise ValueError("unordered bars")
    if times[-1] > 360:
        return "STALE bars"
    bars = [[price(r[k]) for k in ("open", "high", "low", "close")] for r in rows]
    top, bottom = max(b[1] for b in bars), min(b[2] for b in bars)
    out = ['<svg viewBox="0 0 485 108">']
    for i, (o, h, l, c) in enumerate(bars):
        if not l <= min(o,c) <= max(o,c) <= h:
            raise ValueError("OHLC")
        x = i * 8 + 4
        color = "#43dbbc" if c >= o else "#ff827b"
        a,b,d,e = [4 + 98*(top-v)/(top-bottom or 1) for v in (o,h,l,c)]
        out.append(f'<path stroke="{color}" d="M{x} {b} V{d}"/>'
                   f'<rect fill="{color}" x="{x-2.5}" y="{min(a,e)}" width="5" height="{max(1,abs(a-e))}"/>')
    return "".join(out) + f"</svg>5m | range {bottom:.2f} - {top:.2f} | last bar {times[-1]:.0f}s old (may be forming)"


def snapshot(ctx, active, now):
    lines = []
    for kind, code in active:
        try:
            if kind == "quote":
                ret, frame = ctx.get_stock_quote([code])
            elif kind == "chart":
                ret, frame = ctx.get_cur_kline(code, 60, ktype="K_5M", autype="NONE")
            else:
                ret, frame = ctx.get_order_book(code, num=1)
            if ret != 0:
                raise ValueError("data unavailable")
            if kind == "book":
                value = book(frame, code, now())
            elif kind == "chart":
                value = chart(frame.to_dict("records"), code, now())
            else:
                row, = frame.to_dict("records")
                if row["code"] != code or row.get("suspension"):
                    raise ValueError("unusable quote")
                seconds = age(f'{row["data_date"]} {row["data_time"]}', now())
                value = ("$%.2f" % price(row["last_price"]) if seconds <= 15 else "STALE")
                value += " | %.1fs old" % seconds
        except (ValueError, TypeError, IndexError, KeyError, AttributeError, OverflowError):
            value = "UNAVAILABLE - check rights, timestamps and symbol"
        lines.append(f"<section>{code} {kind} &nbsp; {value}</section>")
    return lines


def publish(lines):
    stamp = datetime.now(timezone.utc)
    page = f"""<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=5>
    <title>Astronaut OpenD</title><style>body{{background:#091627;color:#e4efff;font:16px system-ui;
    margin:4% auto;max-width:900px}}section{{padding:10px;border-bottom:1px solid #284056}}
    svg{{display:block;width:100%;max-width:580px}}strong{{color:#ff827b}}</style>
    <h2>Astronaut / OpenD</h2>Research only · provider data · report refreshed every 5s
    <p>{stamp.astimezone(NY):%Y-%m-%d %H:%M:%S} ET · ages at capture · check broker before use</p>
    <strong id="warning"></strong><main>{''.join(lines)}</main>
    <script>function check(){{if(Math.abs(Date.now()-{int(stamp.timestamp()*1000)})>15000){{
    document.querySelector('main').hidden=true;document.getElementById('warning').textContent='STALE REPORT';}}}}
    check();setInterval(check,1000)
    try {{
      document.querySelectorAll("details").forEach(d=>{{
        const k=d.parentNode.querySelector("b").textContent.split(" ")[0];
        d.open=sessionStorage.getItem(k)==="1";
        d.ontoggle=()=>sessionStorage.setItem(k,d.open?"1":"0");
      }})
    }} catch(e) {{}}</script>"""
    tmp = REPORT.with_suffix(".tmp")
    tmp.write_text(page, encoding="utf8")
    os.replace(tmp, REPORT)


def subscribe(ctx, sdk, options):
    active, denied = [], []
    for kind, symbols, sub in [
        ("quote", STOCKS, sdk.SubType.QUOTE), ("chart", STOCKS, sdk.SubType.K_5M),
        ("book", options, sdk.SubType.ORDER_BOOK)]:
        for code in symbols:
            ret, msg = ctx.subscribe([code], [sub], subscribe_push=False)
            if ret == sdk.RET_OK:
                active.append((kind, code))
            else:
                denied.append(f"<p>{code} {kind} denied: {html.escape(str(msg)[:150])}</p>")
    return active, denied


def main():
    import moomoo as sdk
    options = sys.argv[1:] or OPTIONS
    if not all(re.fullmatch(r"US[.][A-Z]+[0-9]{6}[CP][0-9]+", c) for c in options):
        raise SystemExit("Expected OpenD US option codes")
    port = int(os.getenv("ASTRONAUT_OPEND_PORT", "11111"))
    publish(["Checking OpenD login..."])
    print(REPORT, flush=True)
    delay = 5
    while True:
        ctx = None
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=3):
                pass
            ctx = sdk.OpenQuoteContext(host="127.0.0.1", port=port)
            login(ctx)
            active, denied = subscribe(ctx, sdk, options)
            print("Quote login OK. Subscriptions accepted:", len(active), "denied:", len(denied), flush=True)
            retry = time.monotonic() + 120
            while True:
                login(ctx)
                lines = snapshot(ctx, active, lambda: datetime.now(timezone.utc))
                publish(denied + lines)
                delay = 5
                time.sleep(5)
                if time.monotonic() >= retry and (denied or all("UNAVAILABLE" in l for l in lines)):
                    break
        except Exception as exc:
            msg = (f"{type(exc).__name__}: check OpenD on 127.0.0.1:{port}, sign in and "
                   f"complete device verification. Retrying in {delay}s.")
            print(msg, flush=True)
            publish([msg])
        finally:
            if ctx is not None:
                try:
                    ctx.close()
                except Exception:
                    pass
        time.sleep(delay)
        delay = min(60, delay * 2)


def supervise():
    publish(["Connecting to OpenD..."])
    if "--coverage" in sys.argv:
        from astronaut_desk import serve
        url=serve()
        print("ASTRONAUT PLATFORM",url,flush=True)
        webbrowser.open(url)
    else:
        webbrowser.open(REPORT.as_uri())
    while True:
        env = dict(os.environ, ASTRONAUT_QUOTE_CHILD="1")
        proc = subprocess.Popen([sys.executable, "-B", "-u", __file__, *sys.argv[1:]], env=env)
        try:
            while proc.poll() is None:
                time.sleep(3)
                if time.time() - REPORT.stat().st_mtime > 85:
                    publish(["OpenD timed out. Check login. Restarting quote reader."])
                    break
            if proc.returncode is not None:
                if "--coverage" not in sys.argv:raise SystemExit(proc.returncode)
                print("Reader exited",proc.returncode,"retrying in 15 seconds",flush=True)
                time.sleep(15)
                publish(["Restarting market reader"])
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    if os.getenv("ASTRONAUT_QUOTE_CHILD") == "1":
        if sys.argv[1:] == ["--coverage"]:
            from opend_coverage import run
            run()
        else:
            main()
    else:
        try:
            supervise()
        finally:
            publish(["Stopped"])

