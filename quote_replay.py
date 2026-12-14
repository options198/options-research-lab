"""Fixed-decision historical quote proxy, never claims actual fills."""
from math import isfinite
from event_forecast import stamp, number


def replay(slot, entry, exit, *, observed_by, clock, fee=.65, slip=.02, max_wait_seconds=30):
    fee=number(fee); slip=number(slip); max_wait_seconds=number(max_wait_seconds)
    if min(fee,slip)<0 or not 0<=max_wait_seconds<=300: raise ValueError('invalid cost or quote window')
    out=dict(slot_id=slot['id'],live_authorized=False,actual_fill_verified=False)
    if slot.get('selection')=='PASS': return dict(out,status='PASS',pnl=0.)
    if slot.get('selection')!='RESEARCH_CANDIDATE': raise ValueError('unsupported selection')
    cid=slot['contract_id']; symbol=slot['symbol']; at=stamp(slot['decision_at']); frozen=stamp(slot['recorded_at']); cutoff=stamp(observed_by)
    target=clock.end(at,slot['horizon_minutes']); expiry=stamp(slot['expires_at'])
    if not at<=frozen<=cutoff or target>=expiry or slot.get('horizon_basis')!=clock.basis:
        raise ValueError('invalid frozen slot chronology or horizon')
    def valid(q,anchor,entry_side):
        if not isinstance(q,dict) or q.get('contract_id')!=cid or q.get('symbol')!=symbol or q.get('multiplier')!=100 or q.get('standard_deliverable') is not True:
            return False
        if q.get('verified') is not True or q.get('rights_cleared') is not True or not q.get('source_id') or not q.get('fingerprint'): return False
        t=stamp(q['quote_at']); cap=stamp(q['available_at'])
        if not anchor<=t<=cap<=cutoff or t>=expiry or not clock.is_open(t):return False
        if entry_side and t<=frozen:return False
        if (t-anchor).total_seconds()>max_wait_seconds:return False
        bid=number(q['bid']);ask=number(q['ask'])
        if not 0<bid<=ask or number(q['bid_size'])<1 or number(q['ask_size'])<1:return False
        return (t,bid,ask)
    def checked(q,anchor,entry_side):
        try:return valid(q,anchor,entry_side)
        except (KeyError,ValueError,TypeError,AttributeError,OverflowError):return False
    a=checked(entry,at,True)
    if not a:return dict(out,status='UNRESOLVED_ENTRY')
    b=checked(exit,target,False)
    if not b or b[0]<=a[0]:return dict(out,status='UNRESOLVED_EXIT')
    debit=100*(a[2]+slip)+fee
    proceeds=100*max(0,b[1]-slip)-fee
    return dict(out,status='QUOTE_PROXY',entry_at=a[0].isoformat(),exit_at=b[0].isoformat(),entry_cost=debit,pnl=proceeds-debit,net_return=(proceeds-debit)/debit)


def summarize(slots):
    rows=list(slots)
    if len({r['slot_id'] for r in rows})!=len(rows):raise ValueError('duplicate slot')
    statuses={k:sum(r['status']==k for r in rows) for k in ('PASS','QUOTE_PROXY','UNRESOLVED_ENTRY','UNRESOLVED_EXIT')}
    if sum(statuses.values())!=len(rows):raise ValueError('unknown slot status')
    complete=statuses['UNRESOLVED_ENTRY']+statuses['UNRESOLVED_EXIT']==0
    known=sum(r['pnl'] for r in rows if r['status'] in ('PASS','QUOTE_PROXY'))
    return dict(slots=len(rows),statuses=statuses,complete=complete,known_pnl=known,total_pnl=known if complete else None,live_authorized=False)
