import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import Mock

from astronaut_archive import database,Session
from astronaut_chain import Surface,SYMBOLS,chunks
from astronaut_contracts import price_event,contract_report
from astronaut_opend import NY


def frame(rows):
    data=Mock()
    data.to_dict.return_value=rows
    return 0,data


class TestSurface(unittest.TestCase):
    def setUp(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.scan=Surface(db,"2026-12-21")
        self.ts=datetime(2026,12,21,10,30,tzinfo=NY).timestamp()

    def test_47_all_dates_and_strikes(self):
        dates=["2026-12-21","2026-12-24","2027-01-20","2029-01-19"]
        self.assertEqual(len(list(chunks(dates))),3)
        ctx=Mock()
        ctx.get_option_expiration_date.return_value=frame([dict(strike_time=d) for d in dates])
        def response(s,start,end):
            return frame([dict(code=s+d[2:].replace("-","")+right[0]+str(k*1000),
                stock_owner=s,strike_time=d,option_type=right,strike_price=k,suspension=False)
                for d in dates if start<=d<=end for right in ("CALL","PUT") for k in (10,20,300)])
        ctx.get_option_chain.side_effect=response
        for _ in SYMBOLS:
            self.scan.expiries(ctx)
        for _ in range(47*3):
            self.scan.discover(ctx,self.ts)
        status=self.scan.status(self.ts)
        self.assertEqual((status["inventory_ready"],status["total"]),(47,47*24))
        self.assertEqual(status["rows"]["AMD"]["puts"],12)
        def snapshot(codes):
            self.assertLessEqual(len(codes),400)
            return frame([dict(code=c,update_time="2026-12-21 10:29:59",bid_price=1,ask_price=1.1,
                         bid_vol=4,ask_vol=2) for c in codes])
        ctx.get_market_snapshot.side_effect=snapshot
        for _ in range(3):
            self.scan.snapshot(ctx,lambda:self.ts)
        status=self.scan.status(self.ts)
        self.assertEqual(sum(r["fresh"] for r in status["rows"].values()),47*24)
        self.assertEqual(self.scan.status(self.ts+30)["rows"]["AMD"]["fresh"],0)

    def test_no_false_completion(self):
        ctx=Mock()
        ctx.get_option_expiration_date.return_value=frame([dict(strike_time="2026-12-24")])
        self.scan.expiries(ctx)
        ctx.get_option_chain.return_value=frame([])
        self.scan.discover(ctx,self.ts)
        self.assertEqual(len(self.scan.pending),1)
        self.assertEqual(self.scan.status(self.ts)["inventory_ready"],0)
        self.scan.todo.extend(["a","b","c"])
        ctx.get_market_snapshot.return_value=(1,"denied")
        self.scan.snapshot(ctx)
        self.assertEqual(sum(map(len,self.scan.retry)),3)

    def test_expiry_failure(self):
        ctx=Mock()
        ctx.get_option_expiration_date.return_value=(1,"timeout")
        self.scan.expiries(ctx)
        self.assertEqual(len(self.scan.listing),47)


class TestContractReplay(unittest.TestCase):
    def setUp(self):
        self.db=database(":memory:")
        self.addCleanup(self.db.close)
        self.start=datetime(2026,12,21,9,30,tzinfo=NY)
        self.s=Session(self.db,self.start,self.start.replace(hour=16,minute=0))
        self.code="US.AMD261224C100000"
        self.event=dict(date=self.s.day,contract=self.code,symbol="AMD",minute=34,
                        status="ENTERED",entry_minute=36,exit_minute=40)
        self.entry=self.s.open+36*60
        self.exit=self.s.open+41*60
        self.s.spec(dict(code=self.code,option_contract_size=100,option_strike_price=100),self.entry-5)

    def book(self,t,b,a,delay=0):
        ts=datetime.fromtimestamp(t-delay,NY).isoformat()
        self.s.book(dict(code=self.code,Bid=[(b,1)],Ask=[(a,1)],
                         svr_recv_time_bid=ts,svr_recv_time_ask=ts),t)

    def test_spread_and_costs(self):
        self.book(self.entry-1,1,1.01)
        self.book(self.entry,1.90,2.10)
        self.book(self.entry+2,1.30,1.40)
        self.book(self.exit-1,6,6.10)
        self.book(self.exit+1,2.05,2.25)
        p=price_event(self.db,self.event)
        self.assertEqual(p["spread_vs_mid_usd"],20)
        self.assertEqual(p["gross_usd"],-5)
        self.assertEqual(p["fees_usd"],.09)
        self.assertEqual(p["net_usd"],-5.09)

    def test_no_stale_fill_or_late_terms(self):
        self.book(self.entry,2,2.01,6)
        self.book(self.entry+6,2,2.01)
        self.assertEqual(price_event(self.db,self.event)["state"],"MISSING_ENTRY")
        self.book(self.entry+1,2,2.01)
        self.assertEqual(price_event(self.db,self.event)["state"],"MISSING_EXIT")
        self.db.execute("UPDATE contract_specs SET received=?",(self.entry+1,))
        self.assertEqual(price_event(self.db,self.event)["state"],"UNVERIFIED_TERMS")

    def test_first100_never_swap_missing(self):
        with tempfile.TemporaryDirectory() as root:
            original=dict(ledger=[self.event]+[dict(status="NO_RETEST") for _ in range(99)],
                          complete=True,entries=1)
            r=contract_report(self.db,Path(root),original)
            self.assertIsNone(r["net_usd"])
            self.assertFalse(r["complete"])
            self.book(self.entry,1.9,2)
            self.book(self.exit,3,3.1)
            r=contract_report(self.db,Path(root),original)
            self.assertEqual((r["priced"],r["passes"],r["net_usd"]),(1,99,99.91))
            self.db.execute("DELETE FROM books")
            self.assertEqual(contract_report(self.db,Path(root),original),r)
