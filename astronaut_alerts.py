"""Research-only momentum screen. No account or order access."""
import time,threading,os,re
from datetime import datetime,timezone
from urllib.request import Request,build_opener,HTTPRedirectHandler
from astronaut_opend import age,NY

def screen(symbol,row,index,now):
    q=row["quote"]
    bars=row["bars"][-6:]
    if len(bars)!=6 or not row.get("forecast"):return
    times=[age(b[0],now) for b in bars]
    if times[-1]>360 or any(a-b!=300 for a,b in zip(times,times[1:])):return
    if any(b[0][:10]!=now.astimezone(NY).date().isoformat() for b in bars):return
    momentum=row["momentum"]
    direction=1 if momentum>0 else -1
    if abs(momentum)<.35 or direction*index<=0:return
    if age(q["provider_time"],now)>15:return
    value=q["price"]
    if direction*(value-row["window_vwap"])<=0:return
    trigger=max(b[2] for b in bars[:-2]) if direction==1 else min(b[3] for b in bars[:-2])
    if min(direction*(v-trigger) for v in (bars[-2][4],value))<=0:return
    if bars[-2][5]<=0 or bars[-2][5]<1.25*sum(b[5] for b in bars[:-2])/4:return
    return contract_check(symbol,row,now,direction,trigger,momentum)


def opening(symbol,row,bench,now,opened):
    elapsed=(now-opened).total_seconds()
    if not 0<=elapsed<3600:return
    pm=row["premarket"]
    if pm["count"]<3 or age(pm["time"],opened)>120:return
    if not row.get("review_session") or row["review_session"]!=row["daily"][-1][0]:return
    direction=1 if pm["gap"]>0 else -1
    if abs(pm["gap"])<.35:return
    bias="Bullish" if direction==1 else "Bearish"
    if row["cases"]["Weekly"]["bias"]!=bias:return
    if row["cases"]["Quarterly"]["bias"] not in (bias,"Mixed"):return
    q=row["quote"]
    trigger=pm["high" if direction==1 else "low"]
    if direction*(q["price"]-trigger)<=0:return
    if direction*(bench["quote"]["price"]-bench["close"])<=0:return
    if bench["daily"][-1][0]!=row["review_session"]:return
    opt=row["call" if direction==1 else "put"]
    times=[q["provider_time"],bench["quote"]["provider_time"],opt["bid_time"],opt["ask_time"],opt["greeks"]["asof"]]
    if max(age(t,now) for t in times)>min(elapsed,15):return
    pick=contract_check(symbol,row,now,direction,trigger,pm["gap"])
    if pick:return dict(pick,opening=True,pre_time=pm["time"])


def contract_check(symbol,row,now,direction,trigger,momentum):
    q=row["quote"]
    value=q["price"]
    side="call" if direction==1 else "put"
    opt=row[side]
    m=opt["greeks"]
    e=opt["estimate"]
    if max(age(t,now) for t in [m["asof"],opt["bid_time"],opt["ask_time"]])>15:return
    code=opt["contract"]
    if not re.fullmatch("US[.]"+re.escape(symbol)+r"\d{6}"+side[0].upper()+r"\d+",code):return
    spread=opt["ask"]-opt["bid"]
    if not (m["implied_volatility"]>0 and 0<opt["bid"]<=opt["ask"] and spread/opt["ask"]<=.06 and .34<=direction*m["delta"]<=.75
            and e["samples"]>=100 and e["ev"]>100*spread+2 and e["days"]>=1):return
    return dict(symbol=symbol,contract=code,side=side,ask=opt["ask"],bid=opt["bid"],ev=e["ev"],
                trigger=round(trigger,2),momentum=round(momentum,2),spot=value,asof=q["provider_time"],
                invalidation=round(trigger,2),risk=round(100*opt["ask"]+e["cost"],2))

def candidates(data,now):
    if data["phase"]!="REGULAR":return []
    rows=data["rows"]
    picks=[]
    local=now.astimezone(NY)
    opened=local.replace(hour=9,minute=30,second=0,microsecond=0)
    early=0<=(local-opened).total_seconds()<3600
    for sym,row in rows.items():
        try:
            bench=rows["SPY" if sym=="QQQ" else "QQQ"]
            if age(bench["quote"]["provider_time"],now)>15:continue
            item=opening(sym,row,bench,now,opened) if early else screen(sym,row,bench["momentum"],now)
            if item:picks.append(item)
        except (KeyError,ValueError,TypeError,IndexError,OverflowError):continue
    return sorted(picks,key=lambda x:x["ev"]/x["risk"],reverse=True)[:3]

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):return None

def notify(topic,*,test=False):
    if not re.fullmatch("[a-f0-9]{48}",topic):raise ValueError("Invalid notification topic")
    req=Request("https://ntfy.sh/"+topic,data=b"Astronaut notification test. No market signal." if test else b"New research candidate. Check the private desk for current status.",headers={"Cache":"no"})
    with build_opener(NoRedirect()).open(req,timeout=6) as response:
        return response.status==200

_test_lock=threading.Lock()
_test_after=0

def test_delivery():
    global _test_after
    topic=os.getenv("ASTRONAUT_NOTIFY_TOPIC")
    if not topic:return "Notifications disabled"
    with _test_lock:
        if time.monotonic()<_test_after:return "Wait one minute before testing again"
        _test_after=time.monotonic()+60
    try:
        if notify(topic,test=True):return "Accepted by ntfy. Check your phone for the test message."
    except Exception:pass
    return "Notification request failed"

def start(state):
    topic=os.getenv("ASTRONAUT_NOTIFY_TOPIC")
    desktop=os.getenv("ASTRONAUT_DESKTOP_ONLY")=="1"
    if not topic and not desktop:return
    def loop():
        recent={}
        previous={}
        next_send=0
        while True:
            try:
                picks=state()["alerts"]
                active={a["contract"]:a["asof"] for a in picks}
                at=time.monotonic()
                eligible=[c for c in active.keys() & previous.keys() if active[c]!=previous[c] and recent.get(c,0)<at]
                previous=active
                if eligible and at>=next_send:
                    next_send=at+300
                    if desktop:
                        print("RESEARCH ALERT",", ".join(sorted(eligible)),"Check Mission Control for fresh details",flush=True)
                        try:
                            import winsound
                            winsound.MessageBeep()
                        except (ImportError,RuntimeError):pass
                    if desktop or notify(topic):
                        recent.update({c:at+1800 for c in eligible})
                        if not desktop:print("Private desk reminder sent",flush=True)
            except Exception as ex:
                previous={}
                print("Alert check failed",type(ex).__name__,flush=True)
            time.sleep(7)
    threading.Thread(target=loop,daemon=True).start()
