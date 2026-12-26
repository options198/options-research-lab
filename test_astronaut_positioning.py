import tempfile
import unittest
from pathlib import Path
from astronaut_positioning import SYMBOLS, load_day, minute, replay, score, setup


class PositioningTests(unittest.TestCase):
    def setUp(self):
        self.bars = {i:(100,100.1,99.95,100) for i in range(65)}
        self.bars[34] = (100,100.4,100,100.3)
        self.bars[35] = (100.3,100.31,100,100.1)
        self.bars[36] = (100.1,100.5,100,100.4)
        self.flow = {i:(1000,0,1) for i in range(30)}
        self.flow.update({i:(30000,0,1) for i in range(30,35)})
        self.event = setup("AMD","2025-01-06",self.bars,self.flow)

    def test_universe(self):
        self.assertEqual(len(set(SYMBOLS)),47)
        self.assertEqual(len(replay([])["rows"]),47)
        self.assertIsNone(replay([])["mean_net_stock_bps"])

    def test_signal_independent_of_future(self):
        self.assertEqual(self.event["minute"],34)
        del self.bars[40]
        self.assertEqual(self.event,setup("AMD","2025-01-06",self.bars,self.flow))
        self.assertEqual(score(self.event,self.bars)["status"],"UNRESOLVED")

    def test_stop_first(self):
        self.assertGreater(score(self.event,self.bars)["net_stock_bps"],0)
        self.bars[36] = (100.1,101,99,100)
        self.assertLess(score(self.event,self.bars)["net_stock_bps"],0)

    def test_pass(self):
        self.bars[35] = (100,101,99,100)
        self.assertEqual(score(self.event,self.bars)["status"],"INVALIDATED")
        self.assertIsNone(setup("AMD","2025-01-06",self.bars,{}))

    def test_first100(self):
        def days():
            for d in ("06","07","08"):
                yield "2025-01-"+d,dict.fromkeys(SYMBOLS,self.bars),dict.fromkeys(SYMBOLS,self.flow)
        result = replay(days())
        self.assertEqual(result["count"],100)
        self.assertEqual(result["entries"],100)
        self.assertEqual(result["ledger"][-1]["symbol"],sorted(SYMBOLS)[5])
        self.assertFalse(result["execution_authorized"])

    def test_mapping(self):
        self.assertEqual(minute("2025-06-02T13:30:00Z")[1],0)
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)/"2025-01-06"
            folder.mkdir()
            (folder/"ohlcv-1m.csv").write_text("ts_event,symbol,open,high,low,close\n2025-01-06T14:30:00Z,AMD,100,101,99,100\n")
            path = folder/"tcbbo.csv"
            row = "AMD   250110C00100000,2025-01-06T14:30:01Z,1,1,1.9,2,2,10\n"
            path.write_text("symbol,ts_recv,sequence,publisher_id,bid_px_00,ask_px_00,price,size\n"+row+row.replace("C00","P00"))
            bars,flow = load_day(folder)
            self.assertEqual(flow["AMD"][0],[2000,0,1])
            path.write_text(path.read_text()+row)
            with self.assertRaises(ValueError):
                load_day(folder)
