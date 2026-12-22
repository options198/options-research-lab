import unittest
from unittest.mock import patch,Mock
from datetime import datetime, timedelta
import astronaut_desk as d

class DeskTests(unittest.TestCase):
    def test_stale_books_and_quotes(self):
        t=datetime.fromisoformat("2026-12-21T10:30:00-05:00")
        p=dict(bar_QQQ=dict(provider_time=t.isoformat(),price=674),
               put=dict(bid_time=t.isoformat(),ask_time=(t-timedelta(seconds=20)).isoformat()))
        self.assertNotIn("put",d.current(dict(packet=p),t))
        self.assertEqual(d.current(dict(packet=p),t+timedelta(seconds=16)),{})

    def test_closed(self):
        def read(path):
            if path.name=="Astronaut-Verification.json":
                return dict(phase="CLOSED",asof=datetime.now(d.timezone.utc).isoformat())
            if path.name=="QQQ.json":
                return dict(bars=[dict(session="2026-12-21",open=1,high=2,low=1,close=2,volume=100,raw_close=2)])
            return {}
        with patch.object(d,"read",read):
            v=d.state()
            self.assertEqual(len(v["rows"]),47)
            self.assertEqual(v["rows"]["QQQ"]["close"],2)
            self.assertNotIn("quote",v["rows"]["QQQ"])

    def test_chat_uses_symbol(self):
        import ameiva_ollama_r26 as llm
        with patch.object(d,"state",return_value=dict(rows={"AMD":dict(daily=[],history=None)},phase="CLOSED",at="test")),patch.object(llm,"chat",return_value=dict(answer="fixture")) as chat,patch.object(llm,"_LOCK",Mock()):
            self.assertEqual(d.ask("AMD","What changed?",""),"fixture")
            self.assertEqual(chat.call_args.args[1]["symbol"],"AMD")

    def test_freeze_and_score(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as path,patch.object(d,"ROOT",Path(path)):
            t=datetime.fromisoformat("2026-12-21T10:30:00-05:00")
            def record(t,v):
                d.journal({"US.QQQ":dict(packet=dict(bar_QQQ=dict(provider_time=t.isoformat(),price=v),
                    forecast=dict(ewma_sigma_ranges_by_minutes={"5":[v-1,v+1]})))},t)
            record(t,100)
            record(t+timedelta(seconds=10),104)
            record(t+timedelta(minutes=5),104)
            self.assertEqual(d.scores()["QQQ"],dict(total=2,scored=1,inside=0))
