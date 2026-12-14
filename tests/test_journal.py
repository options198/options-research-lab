import unittest,tempfile,sqlite3,datetime
from pathlib import Path
from journal import connect,append,verify,UTC
class JournalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.db=connect(Path(self.tmp.name)/'test.db');self.now=datetime.datetime(2026,12,13,16,tzinfo=UTC)
        self.p=dict(mode='shadow',model_version='0.5',data_hash='test',symbol='SPY',decision='PASS',as_of='2026-12-13T15:59:00+00:00',target_end='2026-12-13T17:00:00+00:00',forecast={})
    def tearDown(self):self.db.close();self.tmp.cleanup()
    def test_chain(self):
        a=append(self.db,'prediction',self.p,self.now);anchor=verify(self.db);append(self.db,'research_run',{'id':'test'},self.now);self.assertEqual(verify(self.db,anchor)['count'],2)
    def test_immutable_normal_sql(self):
        append(self.db,'prediction',self.p,self.now)
        for sql in ('UPDATE events SET payload="{}"','DELETE FROM events'):
            with self.assertRaises(sqlite3.IntegrityError):self.db.execute(sql)
    def test_expired(self):
        with self.assertRaises(ValueError):append(self.db,'prediction',self.p,self.now+datetime.timedelta(hours=2))
    def test_outcome(self):
        a=append(self.db,'prediction',self.p,self.now);o={'parent_id':a['event_id'],'observed_at':'2026-12-13T17:00:00+00:00'}
        with self.assertRaises(ValueError):append(self.db,'outcome',o,self.now)
        append(self.db,'outcome',o,self.now+datetime.timedelta(hours=2))
        with self.assertRaises(ValueError):append(self.db,'outcome',o,self.now+datetime.timedelta(hours=2))
    def test_tamper(self):
        append(self.db,'prediction',self.p,self.now);a=verify(self.db);self.db.execute('DROP TRIGGER no_update');self.db.execute("UPDATE events SET payload='{}'")
        with self.assertRaises(ValueError):verify(self.db,a)
    def test_truncate(self):
        append(self.db,'prediction',self.p,self.now);a=verify(self.db);self.db.execute('DROP TRIGGER no_delete');self.db.execute('DELETE FROM events')
        with self.assertRaises(ValueError):verify(self.db,a)
