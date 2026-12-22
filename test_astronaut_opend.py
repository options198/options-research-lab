import unittest
from unittest.mock import Mock, patch
from datetime import datetime
import astronaut_opend as a

now = datetime.fromisoformat("2026-12-21T12:52:05-05:00")
stamp = "2026-12-21 12:52:00"
code = a.OPTIONS[0]
data = dict(code=code, Bid=[(3.4, 5)], Ask=[(3.45, 4)], svr_recv_time_bid=stamp, svr_recv_time_ask=stamp)


class Feed(unittest.TestCase):
    def test_login(self):
        ctx = Mock()
        for state in [{}, {"qot_logined": False}, {"qot_logined": "true"}]:
            ctx.get_global_state.return_value = (0, state)
            with self.assertRaises(ConnectionError):
                a.login(ctx)
        ctx.get_global_state.return_value = (0, {"qot_logined": True})
        a.login(ctx)

    def test_spread(self):
        self.assertIn("3.40", a.book(data, code, now))
        for update in [dict(code="US.AMD"),dict(Ask=[]),dict(Bid=[(4,2)]),
                       dict(Ask=[(float("nan"),3)]),dict(svr_recv_time_bid="0"),
                       dict(svr_recv_time_ask="2026-12-21 12:53:00")]:
            with self.assertRaises((IndexError, ValueError)):
                a.book(data | update, code, now)

    def test_delayed_side(self):
        out = a.book(data | dict(svr_recv_time_bid="2026-12-21 12:37:00"), code, now)
        self.assertIn("STALE",out)
        self.assertNotIn("3.40",out)

    def test_chart(self):
        r = dict(code="US.QQQ", open=674, high=675, low=673, close=675, time_key="2026-12-21 12:50:00")
        self.assertIn("<svg",a.chart([r],"US.QQQ",now))
        with self.assertRaises(ValueError):
            a.chart([r,r],"US.QQQ",now)
        self.assertIn("STALE",a.chart([r | dict(time_key="2026-12-21 12:30:00")],"US.QQQ",now))

    def test_partial_rights(self):
        ctx, sdk = Mock(), Mock()
        sdk.RET_OK = 0
        ctx.subscribe.side_effect = [(0,None)]*10 + [(-1,"<rights>")]
        active, denied = a.subscribe(ctx,sdk,[code])
        self.assertEqual(len(active),10)
        self.assertIn("&lt;rights&gt;",denied[0])

    def test_stock(self):
        ctx, frame = Mock(), Mock()
        ctx.get_stock_quote.return_value = (0,frame)
        for t, expected in [("12:52:00","674.00"),("12:37:00","STALE")]:
            frame.to_dict.return_value = [dict(code="US.QQQ",data_date="2026-12-21",data_time=t,last_price=674)]
            self.assertIn(expected,a.snapshot(ctx,[("quote","US.QQQ")],lambda:now)[0])

    def test_reconnect(self):
        sdk = Mock()
        ctx = sdk.OpenQuoteContext.return_value
        ctx.get_global_state.side_effect = [(0,{}),(0,{"qot_logined":True}), (0,{"qot_logined":True})]
        with patch.dict("sys.modules",moomoo=sdk), patch.object(a.sys,"argv",["monitor"]), patch.object(a,"publish"), patch.object(a.socket,"create_connection"), patch.object(a.time,"sleep",side_effect=[None,KeyboardInterrupt]), patch.object(a,"subscribe",return_value=([],[])):
            with self.assertRaises(KeyboardInterrupt):
                a.main()
        self.assertEqual(ctx.close.call_count,2)

    def test_tape_rejects_open_port_without_login(self):
        import astronaut_boot as boot
        sdk = Mock()
        sdk.TickerHandlerBase = object
        ctx = sdk.OpenQuoteContext.return_value
        ctx.get_global_state.return_value = (0, {"qot_logined":False})
        with patch.dict("sys.modules",moomoo=sdk), patch.object(boot,"database"), patch.object(boot.time,"sleep",side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                boot.tape()
        ctx.subscribe.assert_not_called()
        ctx.close.assert_called_once()
