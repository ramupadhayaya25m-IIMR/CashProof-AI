"""Best-effort NSE public index probe. No circumvention or undocumented auth.
New filing candidates are surfaced for review, not silently used as annual inputs.
"""
import json,urllib.request,urllib.parse
from refresh import check_url

def candidate_links(data,symbol):
 out=[]
 def walk(obj):
  if isinstance(obj,dict):
   if str(obj.get('symbol','')).upper()==symbol:
    for key in ['ixbrl','iXBRL','ixbrlUrl']:
     url=obj.get(key)
     if not isinstance(url,str):continue
     try:check_url(url)
     except ValueError:continue
     out.append({'symbol':symbol,'url':url,'period':str(obj.get('qe_Date','')),'basis':str(obj.get('consolidated','')),'broadcast':str(obj.get('broadcast_Date',''))})
   for v in obj.values():walk(v)
  elif isinstance(obj,list):
   for v in obj:walk(v)
 walk(data);return list({r['url']:r for r in out}.values())
def discover(symbol):
 url='https://www.nseindia.com/api/integrated-filing-results?'+urllib.parse.urlencode({'index':'equities','symbol':symbol})
 try:
  with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'CashProofAcademicPrototype/1.0','Accept':'application/json'}),timeout=7) as f:
   raw=f.read(3_000_001)
  if len(raw)>3_000_000:raise ValueError('Index too large')
  candidates=candidate_links(json.loads(raw),symbol)
  return {'symbol':symbol,'status':'candidate review required' if candidates else 'no validated links in response','candidates':candidates[:20]}
 except Exception as e:return {'symbol':symbol,'status':'index unavailable','error':str(e),'candidates':[]}

def iso_period(text):
 import datetime
 for pattern in ('%d-%b-%Y','%d-%m-%Y','%Y-%m-%d','%d/%m/%Y','%d %b %Y'):
  try:return datetime.datetime.strptime(text.strip(),pattern).date().isoformat()
  except ValueError:pass
 return None

def archive_stamp(url):
 import datetime,re
 m=re.search(r'_(\d{14})_iXBRL_WEB\.html$',url,re.I)
 try:return datetime.datetime.strptime(m.group(1),'%d%m%Y%H%M%S').isoformat() if m else ''
 except ValueError:return ''
