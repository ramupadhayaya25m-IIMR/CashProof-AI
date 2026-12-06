"""CashProof AI — prototype for re-fetching known NSE annual archive documents.
Does NOT discover new filings. Do not bypass exchange access restrictions.
"""
import json, re, urllib.request, urllib.parse, pathlib, datetime, argparse, hashlib
from bs4 import BeautifulSoup
ROOT=pathlib.Path(__file__).parent
LABELS={
'Revenue':'Revenue from operations','PAT group':'Total profit (loss) for period',
'CFO':'Net cash flows from (used in) operating activities',
'CFI':'Net cash flows from (used in) investing activities',
'CFF':'Net cash flows from (used in) financing activities',
'Assets':'Total assets','Equity total':'Total equity','Liabilities':'Total liabilities',
'Current assets':'Total current assets','Current liabilities':'Total current liabilities',
'Inventory':'Inventories','Trade receivables current':'Trade receivables, current',
'Pre-exceptional PBT':'Total profit before exceptional items and tax',
'Exceptional items signed':'Exceptional items','PBT':'Total profit before tax',
'Opening CF cash':'Cash and cash equivalents cash flow statement at beginning of period',
'Closing CF cash':'Cash and cash equivalents cash flow statement at end of period',
'FX effect':'Effect of exchange rate changes on cash and cash equivalents'}
def norm(s):return ' '.join(s.split()).casefold()
def number(s):
    s=s.strip().replace(',','').replace('−','-')
    if s.startswith('(') and s.endswith(')'):s='-'+s[1:-1]
    if not re.fullmatch(r'-?\d+(?:\.\d+)?',s):raise ValueError('Missing or nonnumeric value: '+repr(s))
    return float(s)
def parse(html, expected):
    soup=BeautifulSoup(html,'html.parser')
    rows=[[c.get_text(' ',strip=True) for c in tr.find_all(['td','th'],recursive=False)] for tr in soup.find_all('tr')]
    def matches(label):
        out=[]
        for row in rows:
            for i,c in enumerate(row[:-1]):
                if norm(c)==norm(label):
                    out.append(row[i+1:])
        return out
    def meta(label):
        found=matches(label)
        if not found: raise ValueError('Missing metadata '+label)
        return found[0][-1]
    if norm(meta('NSE Symbol'))!=norm(expected['symbol']):raise ValueError('Company mismatch')
    if norm(meta('Nature of report standalone or consolidated'))!=norm(expected['basis']):raise ValueError('Basis mismatch')
    if norm(meta('Level of rounding used in financial results'))!='lakhs':raise ValueError('Unexpected unit')
    if norm(meta('Description of presentation currency'))!='inr':raise ValueError('Currency mismatch')
    if norm(meta('Reporting Quarter'))!='fourth quarter':raise ValueError('Annual model requires fourth-quarter annual filing')
    if norm(meta('Whether results are audited or unaudited for the Year to date for current period ended/year ended'))!='audited':raise ValueError('Expected audited annual period')
    fy=datetime.datetime.strptime(meta('Date of end of financial year'),'%d-%m-%Y').date().isoformat()
    if fy!=expected['fy_end']:raise ValueError('Period mismatch: '+fy)
    vals={}
    for key,label in LABELS.items():
        found=matches(label)
        # Exact label and first numerical occurrence. Financial results have quarter and YTD; last is YTD.
        nums=[]
        for cells in found:
            try: nums.append(number(cells[-1]))
            except ValueError: continue
        if not nums:raise ValueError('Missing numerical field '+key)
        vals[key]=nums[0]
    validate(vals)
    audit_rows=matches('Declaration of unmodified opinion or statement on impact of audit qualification')
    audit_text=norm(audit_rows[0][-1]) if audit_rows else ''
    audit='unmodified' if audit_text=='declaration of unmodified opinion' else ('review' if audit_text else None)
    return dict(expected,audit_declaration=audit,values_lakh=vals,source_status='Live retrieved; automated identity and bridge checks passed; human review pending',retrieved_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),document_sha256=hashlib.sha256(html.encode()).hexdigest())
def validate(v):
    if min(v['Revenue'],v['Assets'],v['Current liabilities'])<=0:raise ValueError('Invalid denominator')
    checks=[v['Assets']-v['Equity total']-v['Liabilities'],v['Opening CF cash']+v['CFO']+v['CFI']+v['CFF']+v['FX effect']-v['Closing CF cash'],v['Pre-exceptional PBT']+v['Exceptional items signed']-v['PBT']]
    if any(abs(x)>5 for x in checks):raise ValueError('Bridge discrepancy (₹ lakh): '+str(checks))
def check_url(url):
    u=urllib.parse.urlparse(url)
    if u.scheme!='https' or u.hostname not in ['nsearchives.nseindia.com','nsearchives.nseindia.in'] or not u.path.startswith('/corporate/ixbrl/') or not u.path.endswith('.html'):
        raise ValueError('Only official NSE iXBRL archive HTML URLs accepted')
def fetch(url):
    check_url(url)
    req=urllib.request.Request(url,headers={'User-Agent':'CashProofAcademicPrototype/0.1'})
    with urllib.request.urlopen(req,timeout=7) as res:
        check_url(res.geturl())
        data=res.read(8_000_001)
        if len(data)>8_000_000:raise ValueError('Response too large')
        return data.decode(res.headers.get_content_charset() or 'utf-8')
def refresh():
    current=ROOT/'snapshot.json'
    old=json.loads(current.read_text())
    output=[]; log=[]
    for row in old:
        try:
            new=parse(fetch(row['source_url']),row)
            changed={k:{'old':row['values_lakh'][k],'new':val} for k,val in new['values_lakh'].items() if row['values_lakh'].get(k)!=val}
            output.append(new)
            log.append({'symbol':row['symbol'],'status':'retrieved','changes':changed})
        except Exception as e:
            output.append(row)
            log.append({'symbol':row['symbol'],'status':'failed; last verified snapshot retained','error':str(e)})
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    if output!=old:
        hist=ROOT/'history';hist.mkdir(exist_ok=True)
        (hist/(stamp+'.json')).write_text(json.dumps(old,indent=2))
        tmp=ROOT/'snapshot.tmp';tmp.write_text(json.dumps(output,indent=2));tmp.replace(current)
    with (ROOT/'refresh_log.jsonl').open('a') as f:f.write(json.dumps({'attempt_utc':stamp,'results':log})+'\n')
    return log
if __name__=='__main__':print(json.dumps(refresh(),indent=2))
