import unittest,tempfile,csv
from datetime import date,timedelta,datetime,time
from pathlib import Path
from historical import parse,ingest,replay
from intraday import stage,replay as intra_replay,ET

def row(day='2022-09-15',right='put',strike=390,bid=2.55,ask=2.58,spot=390.12,expiry='2022-09-30'):
    e=date.fromisoformat(expiry); c=f'SPY{e:%y%m%d}{right[0].upper()}{strike*1000:08d}'
    return dict(underlying='SPY',contract=c,expiration=expiry,type=right,strike=str(strike),style='A',quote_date=day,bid=str(bid),ask=str(ask),bid_size='56',ask_size='19',underlying_close=str(spot),settlement_time='PM',iv='.2821')

def fixture():
    days=[str(date(2022,9,1)+timedelta(days=i)) for i in range(10)]; rows=[]
    for i,d in enumerate(days):
        for side in ('call','put'):
            rows.append(parse(row(d,side,bid=2+i*.1,ask=2.05+i*.1,spot=389+i*.1,expiry='2022-09-22'),'synthetic_eod'))
    return days,rows

class HistoricalTests(unittest.TestCase):
    def test_published_spy_example(self):
        q=parse(row(expiry='2022-09-16'),'historicaldata_eod'); self.assertEqual(q.contract,'SPY220916P00390000'); self.assertAlmostEqual(q.spread,.03/2.565)
    def test_reject_crossed(self):
        with self.assertRaises(ValueError): parse(row(bid=3),'synthetic_eod')
    def test_reject_adjusted(self):
        r=row(); r['contract']='SPY1'+r['contract'][3:]
        with self.assertRaises(ValueError): parse(r,'synthetic_eod')
    def test_reject_mismatched_strike(self):
        r=row(); r['strike']='391'
        with self.assertRaises(ValueError): parse(r,'synthetic_eod')
    def test_ingest_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.csv'; r=row()
            with p.open('w') as f:
                w=csv.DictWriter(f,fieldnames=r); w.writeheader(); w.writerows([r,r])
            with self.assertRaises(ValueError): ingest(p,'synthetic_eod',{'SPY'})
    def test_ingest_success(self):
        rows,audit=ingest(Path(__file__).parent.parent/"examples/synthetic_eod.csv","synthetic_eod",{"SPY"}); self.assertEqual(len(rows),20); self.assertEqual(audit["sessions"],10)
    def test_baselines(self):
        d,r=fixture(); out=replay(r,d,'SPY'); self.assertEqual(out['mode'],'SYNTHETIC_SOFTWARE_TEST'); self.assertEqual(out['strategies']['five_day_momentum']['resolved'],2); self.assertIn('C',out['strategies']['five_day_momentum']['records'][0]['contract']); self.assertFalse(out['production_authorized'])
    def test_cost(self):
        d,r=fixture(); out=replay(r,d,'SPY'); self.assertAlmostEqual(out['strategies']['always_call']['records'][0]['pnl'],1.7)
    def test_missing_exit(self):
        d,r=fixture(); r=[q for q in r if not(q.day==d[7] and q.right=='C')]; out=replay(r,d,'SPY'); self.assertEqual(out['strategies']['always_call']['counts']['UNRESOLVED_EXIT'],1)
    def test_mixed_source(self):
        d,r=fixture(); r.append(parse(row(),'historicaldata_eod'))
        with self.assertRaises(ValueError): replay(r,d,'SPY')

class IntradayTests(unittest.TestCase):
    def test_entry_lag(self):
        d=date(2022,9,1); ts=[datetime.combine(d,time(h,m),ET) for h,m in [(11,0),(11,30),(11,31),(12,31)]]; k=(date(2022,9,8),390,'C'); quotes={(t,k):(2+i*.1,2.05+i*.1,10,10) for i,t in enumerate(ts)}; spots=dict(zip(ts,[389,390,391,392])); result=intra_replay(quotes,spots,[d]); self.assertAlmostEqual(result['30min_momentum']['records'][0]['pnl'],1.7)
    def test_missing_exact_exit(self):
        d=date(2022,9,1); ts=[datetime.combine(d,time(h,m),ET) for h,m in [(11,0),(11,30),(11,31),(12,32)]]; k=(date(2022,9,8),390,'C'); quotes={(t,k):(2,2.05,10,10) for t in ts}; spots=dict(zip(ts,[389,390,391,392])); self.assertEqual(intra_replay(quotes,spots,[d])['always_call']['counts']['UNRESOLVED_EXIT'],1)
