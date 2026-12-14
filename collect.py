"""Read-only raw data capture. No credentials in logs; no order endpoints."""
import argparse,datetime,json,os,urllib.request,urllib.parse,re,time
from pathlib import Path

def fetch(url,headers):
    requested=datetime.datetime.now(datetime.timezone.utc).isoformat()
    with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=30) as r:
        body=json.load(r)
    return {'requested_at':requested,'received_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'url':url,'payload':body}

def chain(symbol,out):
    headers={'APCA-API-KEY-ID':os.environ['APCA_API_KEY_ID'],'APCA-API-SECRET-KEY':os.environ['APCA_API_SECRET_KEY']}
    url='https://data.alpaca.markets/v1beta1/options/snapshots/'+urllib.parse.quote(symbol,safe=''); token=None; seen=set(); pages=[]
    while True:
        query={'feed':'opra','limit':1000}
        if token: query['page_token']=token
        result=fetch(url+'?'+urllib.parse.urlencode(query),headers); pages.append(result)
        token=result['payload'].get('next_page_token')
        if not token: break
        if token in seen or len(pages)>=100: raise RuntimeError('pagination incomplete')
        seen.add(token); time.sleep(.2)
    save(out,{'source':'alpaca_opra_requested','pages':pages,'note':'Raw snapshots, not normalized historical data; verify entitlements and quote timestamps.'})

def filings(cik,out):
    agent=os.environ['SEC_USER_AGENT']
    if '@' not in agent: raise ValueError('SEC_USER_AGENT must identify your organization and contact email')
    save(out,{'source':'sec_edgar','response':fetch(f'https://data.sec.gov/submissions/CIK{int(cik):010d}.json',{'User-Agent':agent,'Accept':'application/json'})})

def save(out,body):
    p=Path(out); p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x') as f: json.dump(body,f,indent=2)

def main():
    p=argparse.ArgumentParser(); p.add_argument('source',choices=['chain','filings']); p.add_argument('symbol_or_cik'); p.add_argument('output'); a=p.parse_args()
    if a.source=='chain':
        if not re.fullmatch(r'[A-Z][A-Z0-9.]{0,9}',a.symbol_or_cik): raise ValueError('invalid ticker')
        chain(a.symbol_or_cik,a.output)
    else: filings(a.symbol_or_cik,a.output)
if __name__=='__main__': main()
