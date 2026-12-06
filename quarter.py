import re, json, datetime, urllib.request, urllib.parse, hashlib
from bs4 import BeautifulSoup
from refresh import ROOT, norm, number, fetch, check_url

def parse_quarter(html,expected):
 soup=BeautifulSoup(html,'html.parser')
 rows=[[c.get_text(' ',strip=True) for c in tr.find_all(['td','th'],recursive=False)] for tr in soup.find_all('tr')]
 def found(label):return [row[i+1:] for row in rows for i,c in enumerate(row[:-1]) if norm(c)==norm(label)]
 def meta(label):
  a=found(label)
  if not a:raise ValueError('Missing '+label)
  return a[0][-1]
 for label,value in [('NSE Symbol',expected['symbol']),('Nature of report standalone or consolidated',expected['basis']),('Description of presentation currency','INR'),('Level of rounding used in financial results','Lakhs'),('Reporting Quarter',{'06-30':'First quarter','09-30':'Second quarter','12-31':'Third quarter'}[expected['period_end'][5:]])]:
  if norm(meta(label))!=norm(value):raise ValueError('Identity mismatch: '+label)
 if datetime.datetime.strptime(meta('Date of end of reporting period'),'%d-%m-%Y').date().isoformat()!=expected['period_end']:raise ValueError('Wrong interim period')
 vals={}
 for name,label in [('revenue','Revenue from operations'),('PAT','Total profit (loss) for period'),('PBT','Total profit before tax')]:
  p=found(label)[0]; vals['Quarter '+name]=number(p[0]); vals['YTD '+name]=number(p[-1])
 if vals['Quarter revenue']<=0 or vals['YTD revenue']<vals['Quarter revenue']:raise ValueError('Invalid revenue')
 if expected['period_end'].endswith('06-30') and abs(vals['Quarter revenue']-vals['YTD revenue'])>5:raise ValueError('Q1 YTD revenue mismatch')
 return dict(expected,values_lakh=vals,source_status='Live retrieved; identity checked; human review pending',retrieved_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),document_sha256=hashlib.sha256(html.encode()).hexdigest())

def refresh_quarters():
 p=ROOT/'quarter.json'; old=json.loads(p.read_text()); new=[]; logs=[]
 for r in old:
  try:
   updated=parse_quarter(fetch(r['source_url']),r);new.append(updated);logs.append({'symbol':r['symbol'],'period':r['period_end'],'status':'retrieved','changes':{k:{'old':r['values_lakh'][k],'new':v} for k,v in updated['values_lakh'].items() if v!=r['values_lakh'][k]}})
  except Exception as e:new.append(r);logs.append({'symbol':r['symbol'],'period':r['period_end'],'status':'failed; snapshot retained','error':str(e)})
 if new!=old:
  hist=ROOT/'history';hist.mkdir(exist_ok=True);(hist/('quarter-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.json')).write_text(json.dumps(old,indent=2));tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(new,indent=2));tmp.replace(p)
 return logs


def adopt_discovered(discoveries):
 """Promote newer valid interim filings or revisions only. No annual roll-forward."""
 from discovery import iso_period,archive_stamp
 from datetime import date
 p=ROOT/'quarter.json'; old=json.loads(p.read_text());new=[];logs=[]
 for row in old:
  options=[]
  for group in discoveries:
   if group.get('symbol')!=row['symbol']:continue
   for c in group.get('candidates',[]):
    per=iso_period(c['period']); stamp=archive_stamp(c['url']); oldstamp=archive_stamp(row['source_url'])
    if not per or per>date.today().isoformat() or per[5:] not in ('06-30','09-30','12-31'):continue
    if per<row['period_end'] or (per==row['period_end'] and (not stamp or stamp<=oldstamp)):continue
    if c['basis'].lower() not in ('',row['basis'].lower()):continue
    options.append((per,stamp,c))
  chosen=row; errors=[]
  for per,stamp,c in sorted(options,key=lambda t:(t[0],t[1]),reverse=True)[:3]:
   try:
    expected=dict(row,period_end=per,source_url=c['url']);expected.pop('board_date',None)
    chosen=parse_quarter(fetch(c['url']),expected);logs.append({'symbol':row['symbol'],'status':'new or revised interim adopted','old_period':row['period_end'],'new_period':per,'source':c['url']});break
   except Exception as e:errors.append(str(e))
  if chosen==row:logs.append({'symbol':row['symbol'],'status':'no newer validated interim adopted','errors':errors})
  new.append(chosen)
 if new!=old:
  hist=ROOT/'history';hist.mkdir(exist_ok=True);(hist/('quarter-discovery-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.json')).write_text(json.dumps(old,indent=2));tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(new,indent=2));tmp.replace(p)
 return logs
