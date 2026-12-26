"""Provider freshness audit. No account, trade or subscription purchase APIs."""
import ast
from datetime import datetime, timedelta, timezone
import html
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from astronaut_opend import NY, OPTIONS, age, book, chart, login, price, publish
from ameiva_moomoo_discovery_r23 import select

OWNERS = r"""
$ErrorActionPreference='Stop'
$ids = @(Get-Process | Where-Object { $_.ProcessName -match '^(moomoo|futu)[_ -]?opend.*$|^opend$' } |
    ForEach-Object { $_.Id })
if ($ids.Count) {
    Get-NetTCPConnection -State Listen | Where-Object {
        $_.OwningProcess -in $ids -and $_.LocalAddress -in '127.0.0.1','0.0.0.0','::'
    } | Select-Object -ExpandProperty LocalPort -Unique
}
"""


def ports():
    text = subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive",
                                    "-Command", OWNERS], text=True, timeout=15)
    values = {int(v) for v in text.split() if v.isdigit() and 0 < int(v) <= 65535}
    preferred = int(os.getenv("ASTRONAUT_OPEND_PORT", "11111"))
    return sorted(values, key=lambda v: (v != preferred, v != 11111, v))


def discover():
    for port in ports():
        try:
            r = subprocess.run([sys.executable, "-B", __file__, "--probe", str(port)],
                               capture_output=True, timeout=12)
            if r.returncode == 0 and b"ASTRONAUT_QUOTE_READY" in r.stdout:
                return port
        except subprocess.TimeoutExpired:
            continue
    return None


def connect(sdk, port):
    ctx = sdk.OpenQuoteContext(host="127.0.0.1", port=port)
    try:
        login(ctx)
        return ctx
    except Exception:
        ctx.close()
        raise


def now():
    return datetime.now(timezone.utc)


def checked(pair):
    ret, result = pair
    if ret != 0:
        raise ValueError(str(result)[:120])
    return result


def reason(exc):
    return html.escape(str(exc)[:120] or type(exc).__name__)


def quotes(ctx, codes):
    out = {}
    if codes:
        try:
            rows = checked(ctx.get_stock_quote(codes)).to_dict("records")
            for row in rows:
                code = row["code"]
                if code in codes:
                    out[code] = None if code in out else row
        except ValueError:
            if len(codes) > 1:
                mid = len(codes)//2
                for part in (codes[:mid], codes[mid:]):
                    out.update(quotes(ctx, part))
    return out


def spot(row, stamp):
    if not row or row.get("suspension"):
        raise ValueError("missing or halted")
    seconds = age(f'{row["data_date"]} {row["data_time"]}', stamp)
    if seconds > 15:
        raise ValueError(f"STALE {seconds:.0f}s")
    return price(row["last_price"]), seconds


# Only contract identifiers and strike metadata are reusable at the open.
WARM={}

def chain(ctx,code,day):
    if getattr(ctx,"_astronaut_surface",False) is True:
        from astronaut_chain import reserve
        if not reserve():
            raise ValueError("chain budget pending")
    return checked(ctx.get_option_chain(code,start=day.isoformat(),
                    end=(day+timedelta(days=14)).isoformat())).to_dict("records")

def warm_chain(ctx,code,day):
    if WARM.get(code,(None,))[0]==day:return
    fields=("code","stock_owner","strike_price","strike_time","option_type","suspension")
    rows=[{k:r.get(k) for k in fields} for r in chain(ctx,code,day)
          if r.get("stock_owner")==code and str(r.get("strike_time",""))>day.isoformat()]
    if rows:WARM[code]=(day,rows)

def contracts(ctx, code, value, day):
    rows=chain(ctx,code,day)
    if os.getenv("ASTRONAUT_REMOTE")=="1" or os.getenv("ASTRONAUT_DESKTOP_ONLY")=="1":
        # The research screen requires a full session of remaining time.
        rows=[r for r in rows if str(r.get("strike_time",""))>day.isoformat()]
    pair = select(rows, code[3:], value, day, per_side=1)
    if len(pair) != 2:
        raise ValueError("No eligible call/put pair")
    return pair


def subscribe_one(ctx, code, kind, errors):
    try:
        checked(ctx.subscribe([code], [kind], subscribe_push=False))
        errors.pop((code, kind), None)
        return True
    except ValueError as exc:
        errors[code,kind] = reason(exc)
        return False


def draw(codes, rows, bars, pairs, books, errors, sdk, stamp, port, pins):
    totals = [0]*4
    sections = []
    def premium(c):
        try:
            item = books.get(c)
            if not isinstance(item, dict):
                raise ValueError("waiting for book")
            return book(item, c, stamp)
        except (ValueError, TypeError, IndexError, KeyError, OverflowError) as e:
            return errors.get((c,sdk.SubType.ORDER_BOOK), reason(e))
    for c in codes:
        try:
            p, sec = spot(rows.get(c), stamp)
            quote = f"${p:.2f} ({sec:.1f}s)"
            totals[0] += 1
        except (KeyError, TypeError, ValueError, OverflowError) as e:
            quote = errors.get((c,sdk.SubType.QUOTE), reason(e))
        try:
            view = chart(bars[c],c,stamp)
            totals[1] += int(view.startswith("<svg"))
        except (KeyError, ValueError, TypeError, OverflowError):
            view = errors.get((c,sdk.SubType.K_5M),"waiting for bars")
        opts = []
        for i, contract in enumerate(pairs.get(c, [])):
            result = premium(contract)
            totals[i+2] += int(result.startswith("bid $"))
            opts.append(f"{contract} {result}")
        detail = "<br>".join(opts) or errors.get((c,"chain"),"chain pending")
        sections.append(f"<section><b>{c} {quote}</b><br>{detail}<details><summary>5m chart</summary>{view}</details></section>")
    summary = " | ".join(f"{label} {n}/{len(codes)}" for label,n in zip(
        ["Stocks","5m bars","Calls","Puts"], totals))
    pinned = [f"<p>{c} {premium(c)}</p>" for c in pins]
    return [f"<p>Port {port} · {summary}</p>Age checks only: 15s quotes and both book sides, 360s bars. Near-money pair at discovery.", *pinned, *sections], summary


def accept_book(books,code,candidate,stamp):
    try:
        if not book(candidate,code,stamp).startswith("bid $"):
            return
        old=books.get(code)
        if old and any(age(candidate[key],stamp)>age(old[key],stamp)
                       for key in ("svr_recv_time_bid","svr_recv_time_ask")):
            return
        books[code]=candidate
    except (ValueError,TypeError,KeyError,IndexError,OverflowError):
        return


def monitor(ctx, sdk, port, codes, brain=None, session_check=None, archive=None):
    day = now().astimezone(NY).date()
    pins = [c for c in OPTIONS if datetime.strptime(c.split(".")[1].lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")[:6],"%y%m%d").date() >= day]
    errors, bars, pairs, books = {}, {}, {}, {}
    active, pending = set(), list(codes)
    pushed = {}
    streaming = brain is not None and hasattr(sdk, "OrderBookHandlerBase")
    if streaming:
        class Books(sdk.OrderBookHandlerBase):
            def on_recv_rsp(self, rsp):
                ret, data = super().on_recv_rsp(rsp)
                if ret == 0 and isinstance(data,dict) and data.get("code"):
                    pushed[data["code"]] = data
                    if archive is not None:
                        archive.put("book",[data])
                return ret,data
        ctx.set_handler(Books())
    book_index=0
    next_metrics=0
    def add_book(c):
        if not streaming:
            return subscribe_one(ctx,c,st.ORDER_BOOK,errors)
        ret,msg=ctx.subscribe([c],[st.ORDER_BOOK],subscribe_push=True)
        if ret:
            errors[c,st.ORDER_BOOK]=reason(msg)
            return False
        return True
    next_chain = retry = index = 0
    previous = None
    st = sdk.SubType
    while now().astimezone(NY).date() == day:
        if session_check is not None:
            if not session_check(now()):
                return
        login(ctx)
        if time.monotonic() >= retry:
            for c in pins:
                if c not in active and add_book(c):
                    active.add(c)
            for kind in (st.QUOTE, st.K_5M):
                missing = [c for c in codes if (c,kind) not in active]
                for j in range(0,len(missing),10):
                    batch = missing[j:j+10]
                    ret,_ = ctx.subscribe(batch,[kind],subscribe_push=False)
                    for c in batch:
                        if ret == 0 or subscribe_one(ctx,c,kind,errors):
                            active.add((c,kind))
                            errors.pop((c,kind),None)
            for pair in pairs.values():
                for c in pair:
                    if c not in active and add_book(c):
                        active.add(c)
            retry = time.monotonic()+180
        rows = quotes(ctx,[c for c in codes if (c,st.QUOTE) in active])
        if pending and WARM:
            # Select at the fresh opening spot, never yesterday's closing premium.
            for c in list(pending):
                if c not in WARM:continue
                try:
                    t=now()
                    value,seconds=spot(rows.get(c),t)
                    if (t-timedelta(seconds=seconds)).astimezone(NY).time().isoformat()<"09:30":continue
                    date_cached,records=WARM.pop(c)
                    if date_cached!=day:continue
                    pair=select(records,c[3:],value,day,per_side=1)
                    if len(pair)==2:
                        pairs[c]=pair
                        pending.remove(c)
                except (TypeError,ValueError,KeyError):continue
            missing_books=[o for pair in pairs.values() for o in pair if o not in active]
            for j in range(0,len(missing_books),8):
                batch=missing_books[j:j+8]
                if ctx.subscribe(batch,[st.ORDER_BOOK],subscribe_push=streaming)[0]==0:
                    active.update(batch)
                else:
                    for opt in batch:
                        if add_book(opt):active.add(opt)
        if pending and time.monotonic() >= next_chain:
            c = pending.pop(0)
            try:
                tick=now()
                value,seconds = spot(rows.get(c),tick)
                if (tick-timedelta(seconds=seconds)).astimezone(NY).time().isoformat()<"09:30":
                    raise ValueError("awaiting opening print")
                next_chain = time.monotonic()+3.3
                pairs[c] = contracts(ctx,c,value,day)
                for opt in pairs[c]:
                    if opt not in active and add_book(opt):
                        active.add(opt)
            except (KeyError, ValueError, TypeError, OverflowError) as exc:
                errors[c,"chain"] = reason(exc)
                pending.append(c)
        for _ in range(min(10,len(codes))):
            c = codes[index % len(codes)]
            index += 1
            if (c,st.K_5M) in active:
                ret,frame = ctx.get_cur_kline(c,60,ktype=st.K_5M,autype=sdk.AuType.NONE)
                if ret == 0:
                    # Some gateways include a future-labelled interval. Never use it.
                    stamp=now()
                    valid=[]
                    for item in frame.to_dict("records"):
                        try:
                            age(item["time_key"],stamp)
                        except (ValueError,TypeError,KeyError):
                            continue
                        valid.append(item)
                    if valid:
                        bars[c]=valid
                        errors.pop((c,st.K_5M),None)
                    else:
                        errors[c,st.K_5M]="No valid provider timestamps"
                else:
                    errors[c,st.K_5M] = html.escape(str(frame)[:100])
        wanted=list(dict.fromkeys(pins+[o for pair in pairs.values() for o in pair]))
        if streaming and wanted:
            # Consume each push once. A cached callback must not overwrite later polls.
            for key in list(pushed):
                candidate=pushed.pop(key,None)
                if candidate is not None:
                    accept_book(books,key,candidate,now())
            rotated=wanted[book_index:]+wanted[:book_index]
            def needs_poll(c):
                try:
                    return not book(books[c],c,now()).startswith("bid $")
                except (TypeError,ValueError,KeyError,IndexError,OverflowError):
                    return True
            book_index=(book_index+8)%len(wanted)
            wanted=sorted(rotated,key=lambda c:not needs_poll(c))[:8]
        for c in wanted:
            if c in active:
                ret,data = ctx.get_order_book(c,num=1)
                if ret==0:
                    accept_book(books,c,data,now())
                    if archive is not None:
                        archive.put("book",[data])
                    errors.pop((c,st.ORDER_BOOK),None)
                if ret:
                    errors[c,st.ORDER_BOOK] = html.escape(str(data)[:100])
        if brain is not None:
            rows=quotes(ctx,[c for c in codes if (c,st.QUOTE) in active])
        if brain is not None and time.monotonic()>=next_metrics:
            from astronaut_broker import analytics
            next_metrics=time.monotonic()+5
            try:
                brain.metrics=analytics(ctx,[c for pair in pairs.values() for c in pair],None,archive)
            except Exception:
                brain.metrics={}
        stamp=now()
        lines, summary = draw(codes,rows,bars,pairs,books,errors,sdk,stamp,port,pins)
        if brain is not None:
            sections=lines[-len(codes):]
            detail=brain.update(rows,bars,pairs,books,stamp,sections)
            lines[-len(codes):]=sections
            lines.insert(0,"<p>"+html.escape(detail)+" · PASS / no execution</p>")
            summary+=" | "+detail
        publish(lines)
        if summary != previous:
            print(summary,flush=True)
            previous = summary
        if archive is not None:
            try:
                archive.step(pairs,active)
            except Exception as exc:
                print("Archive subscription pending",reason(exc),flush=True)
        time.sleep(3.4)


def universe():
    # The scanner imports calendar and analysis packages. Read only its GROUPS literal.
    source = Path(__file__).with_name("ameiva_managed_scanner.py").read_text(encoding="utf-8-sig")
    groups, = [ast.literal_eval(n.value) for n in ast.parse(source).body
               if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="GROUPS" for t in n.targets)]
    symbols = list(dict.fromkeys(s for group in groups.values() for s in group.split()))
    if len(symbols)!=47 or any(not re.fullmatch("[A-Z0-9]+",s) for s in symbols):
        raise ValueError("Unexpected scanner universe")
    return ["US."+s for s in symbols]


def run():
    import moomoo as sdk
    from astronaut_live_brain import Brain
    codes = universe()
    brain=Brain(codes)
    from astronaut_overnight import start,session
    start(brain)
    import threading
    from astronaut_continuous import extended
    threading.Thread(target=extended,args=(sdk,codes),daemon=True).start()
    previous=None
    while True:
        ctx = None
        try:
            while not session(now()):
                stamp=now()
                lines=[f"<section><b>{c}</b></section>" for c in codes]
                status=brain.update({}, {}, {}, {}, stamp, lines)
                publish(["<p>"+html.escape(status)+"</p>",*lines])
                if status!=previous:
                    print(status,flush=True)
                    previous=status
                time.sleep(5)
            brain.phase="CONNECTING"
            brain.reset()
            port = discover()
            if not port:
                raise ConnectionError("No authenticated OpenD listener. Check login and API settings.")
            ctx = connect(sdk,port)
            print("OpenD quote login confirmed on",port,flush=True)
            archive=None
            try:
                if os.getenv("ASTRONAUT_ARCHIVE","1")!="0":
                    from astronaut_archive import Recorder
                    from ameiva_integrity import session_bounds
                    ctx._astronaut_surface=True
                    archive=Recorder(sdk,ctx,*session_bounds(now().astimezone(NY).date()))
            except Exception as exc:
                print("Archive start failed",reason(exc),flush=True)
            try:
                monitor(ctx,sdk,port,codes,brain,session,archive)
            finally:
                if archive is not None:
                    archive.stop.set()
                    archive.worker.join(timeout=8)
                    archive.surface.join(timeout=8)
        except Exception as e:
            msg = f"{type(e).__name__}: {reason(e)}. Rediscovering in 15s."
            publish([msg])
            print(msg,flush=True)
        finally:
            brain.reset()
            if ctx is not None:
                ctx.close()
        time.sleep(5)


if __name__ == "__main__":
    import moomoo as sdk
    ctx = connect(sdk,int(sys.argv[2]))
    ctx.close()
    print("ASTRONAUT_QUOTE_READY",flush=True)
