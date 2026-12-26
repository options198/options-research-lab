"""Private, bounded public-feed headline monitor. No article-body scraping or paid calls."""
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from xml.etree import ElementTree as ET
from pathlib import Path
from contextlib import closing
import sqlite3
import re

UTC=timezone.utc
FEEDS={
    "BBC World": "https://feeds.bbci.co.uk/news/world/rss.xml",
    "BBC Business": "https://feeds.bbci.co.uk/news/business/rss.xml",
    "Federal Reserve": "https://www.federalreserve.gov/feeds/press_all.xml",
    "Federal Reserve speeches": "https://www.federalreserve.gov/feeds/speeches_and_testimony.xml",
    "ECB": "https://www.ecb.europa.eu/rss/press.html",
    "Bank of Japan": "https://www.boj.or.jp/en/rss/whatsnew.xml",
    "WTO news": "https://www.wto.org/library/rss/latest_news_e.xml",
}
MAX_BYTES=2_000_000
def now():return datetime.now(UTC)
def topic(title):
    text=title.lower()
    for label,pattern in (
        ("MONETARY_POLICY",r"interest rate|central bank|monetary|inflation|federal reserve|\bfed\b|bank of japan|\becb\b|bond yield"),
        ("TRADE_POLICY",r"tariff|sanction|export control|trade war|trade policy|world trade"),
        ("ENERGY",r"\boil\b|\bgas\b|energy|opec|shipping|hormuz"),
        ("GEOPOLITICS",r"conflict|ceasefire|military|election|diplomatic|geopolitic|\bwar\b"),
        ("CORPORATE",r"earnings|guidance|acqui[rs]|merger|semiconductor|chipmaker|bankruptcy")):
        if re.search(pattern,text):return label
    return "GENERAL"
def pubdate(value,at):
    if not value:return None,"MISSING"
    text=value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}",text):return None,"DATE_ONLY:"+text
    try:
        try:t=datetime.fromisoformat(text.replace("Z","+00:00"))
        except ValueError:t=parsedate_to_datetime(text)
        if t.tzinfo is None:return None,"TIMEZONE_MISSING"
        t=t.astimezone(UTC)
        if t>at:return None,"FUTURE_TIMESTAMP"
        return t.isoformat(),"PUBLISHER_REPORTED"
    except (TypeError,ValueError,OverflowError):return None,"INVALID"
def parse(raw,source,at):
    if len(raw)>MAX_BYTES or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():raise ValueError("unsafe or oversized feed")
    root=ET.fromstring(raw)
    def local(tag):return tag.split("}")[-1]
    if local(root.tag) not in ("rss","feed","RDF"):raise ValueError("not a feed")
    rows={}
    for item in (x for x in root.iter() if local(x.tag) in ("item","entry")):
        if len(rows)>=100:break
        fields={local(x.tag):x for x in item}
        def val(*keys):
            for key in keys:
                x=fields.get(key)
                if x is not None and x.text and x.text.strip():return x.text.strip()
            return None
        title=val("title")
        link=val("link")
        if not link:
            for x in item:
                if local(x.tag)=="link" and x.get("rel","alternate")=="alternate" and x.get("href"):
                    link=x.get("href");break
        if not title or not link or len(link)>2000:continue
        u=urlsplit(link)
        if u.scheme not in ("http","https") or not u.hostname or u.username or u.password:continue
        # Do not fetch these article URLs or execute publisher content.
        title=" ".join(title.split())[:500]
        published,precision=pubdate(val("pubDate","published","date"),at)
        rows[link]={"source":source,"title":title,"url":link,"published_at":published,
                    "publication_status":precision,"first_seen_at":at.isoformat(),"category":topic(title)}
    return list(rows.values())

class SameHostRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urlsplit(newurl)
        if u.scheme!="https" or u.hostname!=urlsplit(req.full_url).hostname or u.username or u.password or u.port not in (None,443):
            raise ValueError("cross-host or insecure redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def fetch(url):
    with build_opener(SameHostRedirect()).open(Request(url,headers={"User-Agent":"Ameiva private RSS reader/1.0","Accept":"application/rss+xml, application/atom+xml, application/xml, text/xml"}),timeout=8) as response:
        raw=response.read(MAX_BYTES+1)
    return raw

def db(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(root/"ameiva_global_news.sqlite3",timeout=3)
    conn.execute("CREATE TABLE IF NOT EXISTS headlines(url TEXT PRIMARY KEY,source TEXT,title TEXT,published_at TEXT,publication_status TEXT,first_seen_at TEXT,category TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS feeds(source TEXT PRIMARY KEY,last_attempt_at TEXT,last_success_at TEXT,status TEXT,count INTEGER,error TEXT)")
    return conn

def cycle(root,*,fetcher=fetch,clock=now,feeds=None):
    feeds=FEEDS if feeds is None else feeds
    results={}
    with closing(db(root)) as conn:
        for source,url in feeds.items():
            try:
                raw=fetcher(url);at=clock();rows=parse(raw,source,at)
                with conn:
                    for row in rows:
                        conn.execute("INSERT OR IGNORE INTO headlines VALUES(:url,:source,:title,:published_at,:publication_status,:first_seen_at,:category)",row)
                    conn.execute("INSERT OR REPLACE INTO feeds VALUES(?,?,?,?,?,?)",(source,at.isoformat(),at.isoformat(),"FETCHED",len(rows),None))
                results[source]={"status":"FETCHED","rows":len(rows)}
            except Exception as exc:
                at=clock()
                with conn:
                    conn.execute("INSERT INTO feeds VALUES(?,?,NULL,'FAILED',0,?) ON CONFLICT(source) DO UPDATE SET last_attempt_at=excluded.last_attempt_at,status='FAILED',error=excluded.error",
                                 (source,at.isoformat(),type(exc).__name__))
                results[source]={"status":"FAILED","reason":type(exc).__name__}
        with conn:
            conn.execute("DELETE FROM headlines WHERE first_seen_at<?",((clock()-timedelta(days=14)).isoformat(),))
    return {"status":"FETCHED" if any(x["status"]=="FETCHED" for x in results.values()) else "ALL_FEEDS_FAILED","feeds":results}

def read(root,at,limit=50):
    base={"status":"NOT_COLLECTED","feeds":[],"rows":[],"coverage_complete":False,"decision":"PASS"}
    path=Path(root)/"ameiva_global_news.sqlite3"
    if not path.is_file():return base
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
            conn.row_factory=sqlite3.Row
            feeds=[dict(r) for r in conn.execute("SELECT * FROM feeds ORDER BY source")]
            for f in feeds:
                last=f["last_success_at"]
                age=(at-datetime.fromisoformat(last)).total_seconds() if last else None
                f["age_seconds"]=age;f["fresh"]=age is not None and 0<=age<=900 and f["status"]=="FETCHED"
            rows=[dict(r) for r in conn.execute("SELECT * FROM headlines WHERE first_seen_at<=? AND first_seen_at>=? ORDER BY first_seen_at DESC, published_at DESC LIMIT ?",
                  (at.isoformat(),(at-timedelta(days=3)).isoformat(),min(100,max(1,limit))))]
            return dict(base,status="PARTIAL_PUBLIC_FEEDS" if any(f["fresh"] for f in feeds) else "STALE_OR_UNAVAILABLE",feeds=feeds,rows=rows)
    except (sqlite3.Error,OSError,ValueError,TypeError):return dict(base,status="READ_ERROR")
