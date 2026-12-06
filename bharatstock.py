"""BharatStock filing refresh; API key stays in server environment."""
import os, json, math, datetime, urllib.request, urllib.error, urllib.parse
from refresh import ROOT
BASE='https://bharatstockapi.com/v1/stocks/'
SYMBOLS=('HAVELLS','CROMPTON','VGUARD','ORIENTELEC')
FIELDS={'revenue':'revenue','PAT':'net_profit','PBT':'profit_before_tax'}

def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def endpoint(symbol,kind):
    if symbol not in SYMBOLS or kind not in ('quarterly','annual'): raise ValueError('Invalid request')
    return BASE+symbol+'/financials?'+urllib.parse.urlencode({'period_type':kind,'page_size':12,'exchange':'NSE'})
def fetch(symbol,kind):
    key=os.environ.get('BHARATSTOCK_API_KEY','').strip()
    if not key: raise ValueError('BHARATSTOCK_API_KEY missing in Render environment')
    req=urllib.request.Request(endpoint(symbol,kind),headers={'X-API-Key':key,'Accept':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=12) as res:
            if urllib.parse.urlparse(res.geturl()).hostname!='bharatstockapi.com': raise ValueError('Unexpected response host')
            body=res.read(2_000_001)
            if len(body)>2_000_000: raise ValueError('Response too large')
            obj=json.loads(body)
    except urllib.error.HTTPError as e: raise ValueError('BharatStock HTTP '+str(e.code)) from None
    if not isinstance(obj,dict) or not isinstance(obj.get('data'),list): raise ValueError('Unexpected response structure')
    if obj.get('exchange') and str(obj['exchange']).upper()!='NSE': raise ValueError('Exchange mismatch')
    return obj['data']
def rows_for(rows,basis,kind,symbol):
    out={}
    for r in rows:
        if str(r.get('consolidation_type','')).casefold()!=basis.casefold(): continue
        if r.get('period_type')!=kind: continue
        if r.get('exchange') and str(r['exchange']).upper()!='NSE': continue
        if r.get('symbol') and str(r['symbol']).upper()!=symbol: continue
        d=datetime.date.fromisoformat(r['period_end_date'])
        if d>datetime.date.today(): continue
        if kind=='quarterly' and (d.isoformat()[5:] not in ('06-30','09-30','12-31','03-31') or (r.get('reported_period_days') or 0)>100): continue
        if kind=='annual' and d.isoformat()[5:]!='03-31': continue
        if d.isoformat() in out: raise ValueError('Duplicate matching period; review required')
        out[d.isoformat()]=r
    return out

def lakh(r,key):
    x=r.get(key)
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x): raise ValueError('Missing or invalid '+key)
    return x/100000

def quarter_update(old,rows):
    matches=rows_for(rows,old['basis'],'quarterly',old['symbol'])
    for period in sorted(matches,reverse=True):
        if period<old['period_end'] or period[5:]=='03-31': continue
        year=int(period[:4]); ends=[f'{year}-06-30',f'{year}-09-30',f'{year}-12-31']; required=ends[:ends.index(period)+1]
        if not all(d in matches for d in required): continue
        try:
            values={}
            for k,field in FIELDS.items():
                values['Quarter '+k]=lakh(matches[period],field)
                values['YTD '+k]=sum(lakh(matches[d],field) for d in required)
            if values['Quarter revenue']<=0 or values['YTD revenue']<values['Quarter revenue']: raise ValueError('Invalid quarterly revenue')
            # Unit and field-semantic cross-check against the known filing on first use.
            if period==old['period_end']:
                for k,v in values.items():
                    ref=old['values_lakh'][k]
                    if abs(v-ref)>max(100,abs(ref)*0.20): raise ValueError('Large discrepancy vs retained filing: '+k)
            new=dict(old,period_end=period,values_lakh=values,source_url=endpoint(old['symbol'],'quarterly'),source_status='BharatStock API / statutory filings; same-basis quarter and calculated fiscal YTD; review pending',retrieved_at=now(),provider='BharatStock')
            new.pop('board_date',None)
            return new
        except ValueError: raise
    raise ValueError('No complete same-basis quarterly sequence at or after retained period')

def annual_summary(old,rows):
    matches=rows_for(rows,old['basis'],'annual',old['symbol'])
    periods=[p for p in sorted(matches,reverse=True) if p>=old['fy_end']]
    if not periods: raise ValueError('No matching annual filing')
    p=periods[0];r=matches[p]; rev=lakh(r,'revenue'); pat=lakh(r,'net_profit'); cfo=lakh(r,'cash_flow_operating'); assets=lakh(r,'total_assets'); eq=lakh(r,'total_equity'); liab=lakh(r,'total_liabilities')
    if rev<=0 or assets<=0 or abs(assets-eq-liab)>max(5,assets*.0001): raise ValueError('Annual balance sheet validation failed')
    if p==old['fy_end'] and abs(rev-old['values_lakh']['Revenue'])>max(100,old['values_lakh']['Revenue']*.2): raise ValueError('Annual revenue unit/definition discrepancy')
    ca=lakh(r,'current_assets'); cl=lakh(r,'current_liabilities')
    if cl<=0: raise ValueError('Invalid current liabilities')
    return {'symbol':old['symbol'],'basis':old['basis'],'period':p,'retrieved_at':now(),'source_url':endpoint(old['symbol'],'annual'),'net_margin':pat/rev,'cfo_margin':cfo/rev,'current_ratio':ca/cl,'liabilities_assets':liab/assets,'cash_conversion':cfo/pat if pat>0 else None,'profit_cash_gap':(pat-cfo)/rev}

def save(path,data):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,indent=2,allow_nan=False));tmp.replace(path)

def refresh_provider():
    qpath=ROOT/'quarter.json'; apath=ROOT/'provider_annual.json'; oldq=json.loads(qpath.read_text()); annual=json.loads((ROOT/'snapshot.json').read_text()); prev={r['symbol']:r for r in annual}; summaries=json.loads(apath.read_text()) if apath.exists() else {}; logs=[]; output=[]
    for old in oldq:
        sym=old['symbol']; entry={'symbol':sym}; new=old
        try:
            new=quarter_update(old,fetch(sym,'quarterly')); changed=old['period_end']!=new['period_end'] or old['values_lakh']!=new['values_lakh'];entry.update(quarterly='retrieved',period=new['period_end'],changed=changed)
        except Exception as e: entry.update(quarterly='retained',quarter_error=str(e))
        output.append(new)
        try:
            summaries[sym]=annual_summary(prev[sym],fetch(sym,'annual'));entry.update(annual='retrieved',annual_period=summaries[sym]['period'])
        except Exception as e: entry.update(annual='retained',annual_error=str(e))
        logs.append(entry)
    if output!=oldq:
        history=ROOT/'history';history.mkdir(exist_ok=True);save(history/('provider-quarter-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.json'),oldq);save(qpath,output)
    save(apath,summaries)
    n=sum(e['quarterly']=='retrieved' for e in logs);a=sum(e['annual']=='retrieved' for e in logs)
    return {'status':f'BharatStock refresh: {n}/4 quarterly, {a}/4 annual comparisons retrieved; {sum(e.get("changed",False) for e in logs)} quarterly changes adopted','provider':'BharatStock','quarterly_retrieved':n,'annual_retrieved':a,'companies':logs,'market':'Dated original snapshot only; no provider price redistribution','annual_model':'Audited FIS retained; live annual comparison separate'}

def summaries():
    p=ROOT/'provider_annual.json';return json.loads(p.read_text()) if p.exists() else {}
