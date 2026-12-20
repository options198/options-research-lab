"""Independent, private five-minute chart polling; descriptive vendor data only."""
import json,os
from datetime import datetime,timezone
from pathlib import Path
from noesis_chart_intelligence import capture,CHART_SYMBOLS

def collect(root,provider=None):
    if provider is None:
        import yfinance as yf
        provider=yf.Ticker
    charts={}
    from ameiva_managed_scanner import UNIVERSE
    for symbol in dict.fromkeys((*CHART_SYMBOLS,*UNIVERSE)):
        try:charts[symbol]=capture(provider(symbol))
        except Exception as exc:charts[symbol]={"status":"PASS","bars":[],"reason":type(exc).__name__}
    payload={"captured_at":datetime.now(timezone.utc).isoformat(),"charts":charts,"verified":False}
    root=Path(root)
    root.mkdir(parents=True,exist_ok=True)
    tmp=root/(".ameiva_charts_"+str(os.getpid())+".tmp")
    with tmp.open("w",encoding="utf-8") as f:json.dump(payload,f,allow_nan=False)
    os.replace(tmp,root/"ameiva_latest_charts.json")
    return payload
def read(root,at):
    try:
        with (Path(root)/"ameiva_latest_charts.json").open(encoding="utf-8") as f:data=json.load(f)
        stamp=datetime.fromisoformat(data["captured_at"])
        if stamp.utcoffset() is None or not 0<=(at-stamp).total_seconds()<=600:return None
        if not isinstance(data["charts"],dict):return None
        return data["charts"]
    except (OSError,ValueError,TypeError,KeyError):return None
def worker(root,stop,interval=300):
    if interval<300:raise ValueError("minimum five-minute polling interval")
    while not stop.is_set():
        try:collect(root)
        except Exception as exc:print("Ameiva chart capture unavailable:",type(exc).__name__,flush=True)
        if stop.wait(interval):break
