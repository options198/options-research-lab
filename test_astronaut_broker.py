from unittest import TestCase
from unittest.mock import Mock,patch
from datetime import datetime,timedelta,timezone
import os, ssl, http.client, contextlib, io
import astronaut_broker as b
from astronaut_desk import Desk
from astronaut_phone import serve_phone

T=datetime.fromisoformat("2026-12-21T11:00:00-05:00")
C="US.QQQ261221C100000"
def frame(rows):
    f=Mock()
    f.to_dict.return_value=rows
    return 0,f

class TestBroker(TestCase):
    def test_metrics(self):
        ctx=Mock()
        row=dict(code=C,update_time=T.isoformat(),option_implied_volatility=24,option_delta=.5,option_gamma=.03,option_theta=-.8,option_vega=.11,option_rho=.01,option_contract_size=100,option_strike_price=100)
        ctx.get_market_snapshot.return_value=frame([row])
        self.assertEqual(b.analytics(ctx,[C],T)[C]["theta"],-.8)
        self.assertFalse(b.analytics(ctx,[C],T+timedelta(seconds=16)))
        self.assertFalse(b.analytics(ctx,["US.A"],T))

    def test_ev(self):
        def cal(day):
            if day.weekday()<5:
                t=datetime.combine(day,datetime.min.time(),tzinfo=T.tzinfo)
                return t+timedelta(hours=9,minutes=30),t+timedelta(hours=16)
        bars=[dict(session=str(T.date()-timedelta(days=i)),close=100) for i in range(130,2,-1)]
        opt=dict(contract=C,bid=1,ask=1.25)
        g=dict(strike_price=100,contract_size=100)
        with patch.dict(os.environ,ASTRONAUT_CONTRACT_COST="1"):
            self.assertEqual(b.scenario("QQQ",dict(price=102),opt,g,bars,T,cal)["ev"],74)
            self.assertIsNone(b.scenario("QQQ",dict(price=102),opt,g,bars[:-1],T,cal))
            self.assertIsNone(b.scenario("QQQ",dict(price=102),opt,dict(g,contract_size=10),bars,T,cal))

    def test_account(self):
        ctx=Mock()
        sdk=Mock()
        sdk.TrdEnv.REAL="REAL"
        item=dict(acc_id=10,trd_env="REAL",trdmarket_auth=["US"],acc_status="ACTIVE")
        ctx.get_acc_list.return_value=frame([item,dict(item,trd_env="SIMULATE")])
        ctx.position_list_query.return_value=frame([dict(code=C,qty=5,pl_val=100,average_cost=3.4,nominal_price=3.6)])
        with patch.dict(os.environ,ASTRONAUT_ACCOUNT=""):
            self.assertEqual(b.positions(ctx,sdk)[0]["pnl"],100)
            ctx.get_acc_list.return_value=frame([item,dict(item,acc_id=11)])
            with self.assertRaises(RuntimeError):b.positions(ctx,sdk)
        ctx.unlock_trade.assert_not_called()
        ctx.place_order.assert_not_called()

    def test_phone(self):
        with contextlib.redirect_stdout(io.StringIO()):
            srv=serve_phone(Desk,"127.0.0.1",0)
        def req(path,pin=None,cookie=""):
            c=http.client.HTTPSConnection("127.0.0.1",srv.server_port,context=ssl._create_unverified_context(),timeout=5)
            c.request("POST" if pin else "GET",path,"code="+pin if pin else None,{"Origin":"https://"+srv.local,"Cookie":cookie})
            r=c.getresponse()
            r.read()
            c.close()
            return r
        try:
            code=srv.pin
            self.assertEqual(req("/state").status,403)
            self.assertEqual(req("/pair","wrong").status,403)
            paired=req("/pair",code)
            self.assertEqual(paired.status,303)
            self.assertEqual(req("/pair",code).status,403)
            self.assertEqual(req("/",cookie=paired.getheader("Set-Cookie").split(";")[0]).status,200)
        finally:
            srv.shutdown()
            srv.server_close()
