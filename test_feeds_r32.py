import unittest,tempfile
from astronaut_feeds_r32 import *
class FeedTests(unittest.TestCase):
    def test_history(self):
        row=('a',10,11,9,10,1)
        self.assertEqual(validate([row,('b',*row[1:])],{'a'}),[row])
        for rows in [[row,row],[('a',10,9,8,10,1)],[('a',10,11,8,float('nan'),1)]]:
            with self.assertRaises(ValueError):validate(rows,{'a'})
    def test_receipts(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            with closing(sqlite3.connect(root/'trades.sqlite')) as d, d:
                d.execute('create table trades(symbol,provider_time,received_ns,push_type)')
                d.executemany('insert into trades values(?,?,?,?)',[(str(n),'raw',n*10**9,'unknown') for n in (1,99,101)])
            r=stock(root,datetime.fromtimestamp(100,timezone.utc))['latest_in_last_2048']
            self.assertEqual([r[k]['recent_receipt'] for k in ('1','99','101')],[False,True,False])
    def test_isolation(self):
        with tempfile.TemporaryDirectory() as t:
            r=report(t,datetime.now(timezone.utc),lambda:1/0,lambda:dict(status='test',feeds=[dict(source='a',fresh=True)],rows=[]))
            self.assertEqual(r['news']['fresh_sources'],['a'])
            self.assertIn('error',r['options'])
            self.assertEqual(r['history']['status'],'WAITING_FOR_FIRST_CHECK')
    def test_no_promotion(self):
        with tempfile.TemporaryDirectory() as t:
            r=report(t,datetime.now(timezone.utc),lambda:dict(rows=[dict(recent_receipt=True)]),lambda:{})
            self.assertEqual(r['options']['recent_callbacks'],1)
            self.assertFalse(r['options']['exchange_authenticated'])
