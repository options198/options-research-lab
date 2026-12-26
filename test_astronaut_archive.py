"""Offline fixtures. Never writes user files or counts synthetic cases as market evidence."""
from datetime import datetime,timedelta
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from astronaut_archive import Session, SYMBOLS, NY, Recorder, RESULT, database, report


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root/"test.sqlite"
        self.db = database(self.path)
        self.addCleanup(self.db.close)
        self.day = datetime(2026,12,21,9,30,tzinfo=NY)
        self.s = Session(self.db,self.day,self.day+timedelta(minutes=390))

    def print_at(self,session,code,m,seq,qty=5,delay=1,source="REALTIME"):
        ts = session.open + m*60 + 10
        def fmt(x):
            return datetime.fromtimestamp(x,NY).replace(tzinfo=None).isoformat()
        session.book(dict(code=code,Bid=[(1.95,4)],Ask=[(2,3)],
                          svr_recv_time_bid=fmt(ts-delay),svr_recv_time_ask=fmt(ts-delay)),ts-delay)
        session.trade(dict(code=code,time=fmt(ts),price=2,volume=qty,type="AUTO_MATCH",
                          sequence=seq,push_data_type=source),ts+.15)

    def test_clock_and_identity(self):
        code = "US.AMD261224C100000"
        for i,delay in enumerate([1,7,-1,0],1):
            self.print_at(self.s,code,i,i,delay=delay)
        self.print_at(self.s,code,5,5,source="CACHE")
        self.print_at(self.s,code,1,1)
        self.print_at(self.s,code.replace("C","P"),1,1)
        self.assertEqual(self.db.execute("SELECT count(*),count(side) FROM prints").fetchone(),(6,2))
        self.assertEqual(self.db.execute("SELECT sum(a) FROM pressure").fetchone(),(1000,))

    def test_gap(self):
        code = "US.AMD261224C100000"
        for t in (0,10,20,30,40,50,60,110,120):
            self.s.heartbeat([code],self.s.open+t)
        self.assertEqual(self.db.execute("SELECT m FROM coverage").fetchall(),[(0,)])

    def test_all_symbols_and_quota_retry(self):
        rec = object.__new__(Recorder)
        rec.sdk = Mock()
        rec.sdk.SubType.K_1M="minute"
        rec.sdk.SubType.TICKER="tick"
        rec.ctx = Mock()
        rec.ctx.subscribe.return_value=(1,"quota")
        rec.ctx.get_cur_kline.return_value=(1,None)
        rec.put = Mock()
        rec.next_fill = float("inf")
        rec.index = 0
        rec.retry,rec.sub = {},set()
        pairs = {"US."+s:["US."+s+"261224"+side+"100000" for side in "CP"] for s in SYMBOLS}
        active = {c for pair in pairs.values() for c in pair}
        rec.step(pairs,active)
        self.assertFalse(rec.sub)
        self.assertTrue(rec.retry)
        rec.retry.clear()
        rec.ctx.subscribe.return_value=(0,None)
        for _ in range(12):
            rec.step(pairs,active)
        self.assertEqual(len(rec.sub),141)
        calls,rows,denied = rec.put.call_args.args[1]
        self.assertEqual((len(calls),len(rows),denied),(47,47,0))

    def test_roundtrip_first100(self):
        for i in range(3):
            start = self.day+timedelta(days=i)
            session = Session(self.db,start,start+timedelta(minutes=390))
            codes = ["US."+s+"261224C100000" for s in SYMBOLS]
            for sec in range(0,35*60+1,20):
                session.heartbeat(codes,session.open+sec)
            for s,code in zip(SYMBOLS,codes):
                self.print_at(session,code,3,1)
                for m in range(30,35):
                    self.print_at(session,code,m,m,150)
                for m in range(65):
                    row = dict(code="US."+s,time_key=(start+timedelta(minutes=m)).isoformat(),
                               open=100.1,low=99.95,close=100,high=100.2)
                    if m==34:
                        row.update(close=100.3,high=100.4)
                    if m==35:
                        row.update(close=100.1)
                    if m==36:
                        row.update(high=100.6)
                    session.bar(row,session.open+4000)
            session.evaluate()
            result = report(self.db,self.root)
            self.assertEqual(result["count"],min(100,47*(i+1)))
        self.assertTrue(result["complete"])
        self.assertEqual(result["entries"],100)
        self.assertEqual(result["ledger"][-1]["symbol"],sorted(SYMBOLS)[5])
        self.db.close()
        other = database(self.path)
        try:
            self.assertEqual(report(other,self.root),result)
            self.assertEqual(json.loads((self.root/RESULT).read_text()),result)
        finally:
            other.close()

    def test_backfill_only_after_signal(self):
        event = dict(date=self.s.day,symbol="AMD",minute=34,level=100,high=101)
        self.db.execute("INSERT INTO signals VALUES(?,?,?,?,?)",
            (self.s.day,"AMD",34,json.dumps(event),'{"status":"MISSING_FOLLOWUP"}'))
        rows = [dict(code="US.AMD",time_key=(self.day+timedelta(minutes=m)).isoformat(),
                     open=100.1,high=100.7,low=100,close=100.4) for m in range(65)]
        rec = object.__new__(Recorder)
        rec.fill(self.db,self.s.day,"AMD",rows,self.s.end+10000)
        self.assertEqual(self.db.execute("SELECT min(m) FROM bars").fetchone()[0],35)
        event = report(self.db,self.root)["ledger"][0]
        self.assertTrue(event["stock_backfill"])
        self.assertEqual(event["status"],"ENTERED")

    def test_missing_followup_is_not_complete(self):
        self.db.executemany("INSERT INTO signals VALUES(?,?,?,?,?)",
            [(str(i),"AMD",34,"{}",'{"status":"MISSING_FOLLOWUP"}') for i in range(100)])
        self.assertFalse(report(self.db,self.root)["complete"])
