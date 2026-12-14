import unittest
from datetime import datetime,timedelta,timezone
from features import Bar,market_features
class Features(unittest.TestCase):
    def test_future_bar_excluded(self):
        t=datetime(2024,1,2,16,30,tzinfo=timezone.utc)
        s=[Bar(t-timedelta(minutes=5*(20-i)),100+i*.1) for i in range(21)]
        b=[Bar(x.available_at,100) for x in s]
        self.assertEqual(market_features(s,b,t),market_features(s+[Bar(t+timedelta(minutes=5),10000)],b,t))
    def test_gap_rejected(self):
        t=datetime(2024,1,2,16,30,tzinfo=timezone.utc)
        s=[Bar(t-timedelta(minutes=5*i),100) for i in range(20)]
        with self.assertRaises(ValueError): market_features(s,s,t)
