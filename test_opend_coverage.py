import unittest
from unittest.mock import Mock, patch
import subprocess
from datetime import datetime
import opend_coverage as o

class Coverage(unittest.TestCase):
    def test_ports(self):
        with patch.object(o.subprocess,"check_output",return_value="11111\n28131\n28131\n99999"),patch.dict(o.os.environ,ASTRONAUT_OPEND_PORT="11111"):
            self.assertEqual(o.ports(),[11111,28131])
            with patch.object(o.subprocess,"run",side_effect=[subprocess.TimeoutExpired("probe",12),Mock(returncode=0,stdout=b"ASTRONAUT_QUOTE_READY")]):
                self.assertEqual(o.discover(),28131)

    def test_no_blind_default(self):
        with patch.object(o,"ports",return_value=[]):
            self.assertIsNone(o.discover())
        with patch.object(o,"ports",return_value=[11111]),patch.object(o.subprocess,"run",return_value=Mock(returncode=0,stdout=b"login failed")):
            self.assertIsNone(o.discover())

    def test_full_cycle(self):
        codes=o.universe()
        self.assertEqual(len(codes),47)
        stamp=datetime.fromisoformat("2026-12-21T12:52:05-05:00")
        ts="2026-12-21 12:52:00"
        ctx=Mock()
        sdk=Mock()
        ctx.get_global_state.return_value=(0,dict(qot_logined=True))
        ctx.subscribe.return_value=(0,None)
        def frame(rows):
            f=Mock()
            f.to_dict.return_value=rows
            return 0,f
        ctx.get_stock_quote.side_effect=lambda cs:frame([dict(code=c,last_price=100,data_date="2026-12-21",data_time="12:52:00") for c in cs])
        ctx.get_cur_kline.side_effect=lambda c,*args,**kw:frame([dict(code=c,time_key="2026-12-21 12:50:00",open=98,high=100,low=97,close=99)])
        ctx.get_option_chain.side_effect=lambda c,**kw:frame([dict(code=c+"261224"+side[0]+"100000",stock_owner=c,suspension=False,option_type=side,strike_price=100,strike_time="2026-12-24") for side in ["CALL","PUT"]])
        ctx.get_order_book.side_effect=lambda c,**kw:(0,dict(code=c,Bid=[(1,4)],Ask=[(2,4)],svr_recv_time_bid=ts,svr_recv_time_ask=ts))
        with patch.object(o,"now",return_value=stamp),patch.object(o,"publish") as pub,patch.object(o.time,"sleep",side_effect=[None]*46+[KeyboardInterrupt]),patch.object(o.time,"monotonic",side_effect=range(0,5000,4)),patch("builtins.print"):
            with self.assertRaises(KeyboardInterrupt):
                o.monitor(ctx,sdk,28131,codes)
            self.assertEqual(pub.call_args.args[0][0].count("47/47"),4)
            self.assertEqual(ctx.get_option_chain.call_count,47)

    def test_partial(self):
        stamp=datetime.fromisoformat("2026-12-21T12:52:05-05:00")
        lines,s=o.draw(["US.QQQ"],{"US.QQQ":dict(data_date="2026-12-21",data_time="12:37:00",last_price=674)}, {},{}, {},{},Mock(),stamp,11111,[])
        self.assertEqual(s.count("0/1"),4)
        self.assertIn("STALE",lines[-1])
