from astronaut_feeds_r34 import *
import unittest,tempfile
from datetime import timedelta
class Feeds(unittest.TestCase):
    def setUp(self):
        self.at=datetime.now(timezone.utc)
        self.r=dict(code='US.SPY270115C700000',bid=2,ask=3,received_at=self.at.isoformat(),observation_kind='PUSH_CALLBACK',recent_receipt=True)
    def test_receipts(self):
        for r,want in [(self.r,1),(dict(self.r,bid=4),0),(dict(self.r,observation_kind='INITIAL_POLL'),0),(dict(self.r,received_at=(self.at-timedelta(seconds=11)).isoformat()),0)]:
            self.assertEqual(len(detail(dict(rows=[r]),self.at)['recent_books']),want)
    def test_history(self):
        with tempfile.TemporaryDirectory() as t:
            folder=Path(t)/'ameiva_raw';folder.mkdir()
            p=folder/'moomoo_1.jsonl';p.write_bytes(json.dumps(self.r).encode())
            m=p.with_suffix('.jsonl.manifest.json')
            m.write_text('{"sha256":"bad"}')
            self.assertEqual(archive(t)['rows'],0)
            m.write_text(json.dumps(dict(sha256=hashlib.sha256(p.read_bytes()).hexdigest(),subscriptions={self.r['code']:dict(accepted=True)})))
            for _ in range(2):self.assertEqual(archive(t)['rows'],1)
    def test_news(self):
        from ameiva_global_news_r25 import read
        with tempfile.TemporaryDirectory() as t:
            raw=f'<rss><channel><item><title>Sample</title><link>https://example.org/story</link><pubDate>{self.at.isoformat()}</pubDate></item></channel></rss>'
            issuer_news(t,fetcher=lambda url:raw.encode(),clock=lambda:self.at)
            n=read(t,self.at)
            self.assertEqual(len(headlines(n,self.at)),1)
            self.assertFalse(headlines(n,self.at+timedelta(hours=2)))
    def test_catalog(self):
        with tempfile.TemporaryDirectory() as t:
            for _ in range(2):self.assertEqual(catalog(t,'SPY',[self.r],self.at),1)
            r=archive(t)
            self.assertEqual((r['contract_days'],r['rows']),(1,0))
