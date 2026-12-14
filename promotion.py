"""Fail-closed research gate; never grants live execution from exploratory results."""
import argparse, json, math
from pathlib import Path

def audit_gate(report):
    if report.get('production_authorized') is not False:
        raise ValueError('expected research-only report')
    result={}
    for name,st in report['results']['0.01'].items():
        a=st['all']; ci=a.get('return_bootstrap_95pct')
        checks={
            'all_signal_slots_resolved': a['resolved']==a['signals'],
            'positive_mean_return': (a.get('mean_return') or 0)>0,
            'positive_lower_uncertainty_bound': bool(ci and ci[0]>0),
            'positive_return_both_periods': all((st[k].get('mean_return') or 0)>0 for k in ('jul_sep','oct_dec')),
            'positive_dollars_at_stress_cost': report['results']['0.05'][name]['all']['pnl']>0,
            'independent_holdout':False,
            'realistic_execution_verified':False,
            'forward_paper_validated':False,
        }
        result[name]={'checks':checks,'research_status':'RESEARCH_ONLY','live_authorized':False,'failed':[k for k,v in checks.items() if not v]}
    return {'strategy_gates':result,'live_authorized':False,'note':'Necessary research checks, not sufficient evidence of profitability. All candidates remain blocked.'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('report');p.add_argument('--out',required=True);a=p.parse_args();Path(a.out).write_text(json.dumps(audit_gate(json.loads(Path(a.report).read_text())),indent=2))
