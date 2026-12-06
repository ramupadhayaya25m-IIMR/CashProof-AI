"""Official daily bhavcopy connector, not a live quote API."""
import io,zipfile,csv,datetime,json,urllib.request,urllib.parse
from refresh import ROOT
SYMBOLS={'HAVELLS','CROMPTON','VGUARD','ORIENTELEC'}
def parse_bhavcopy(data,date,url):
 with zipfile.ZipFile(io.BytesIO(data)) as z:
  files=[x for x in z.infolist() if x.filename.lower().endswith('.csv') and x.file_size<20_000_000]
  if len(files)!=1:raise ValueError('Unexpected bhavcopy archive')
  records=list(csv.DictReader(io.StringIO(z.read(files[0]).decode('utf-8-sig'))))
 out=[]
 for r in records:
  if r.get('TckrSymb') in SYMBOLS and r.get('SctySrs')=='EQ':
   if r.get('TradDt')!=date:raise ValueError('Trade date mismatch')
   price=float(r['ClsPric']);
   if price<=0:raise ValueError('Invalid closing price')
   out.append({'symbol':r['TckrSymb'],'date':date,'close':price,'source_url':url,'source_status':'Official NSE UDiFF bhavcopy; retrieved and validated'})
 if len(out)!=4 or {r['symbol'] for r in out}!=SYMBOLS:raise ValueError('Missing or duplicate symbols')
 return out

def refresh_market():
 p=ROOT/'market.json';old=json.loads(p.read_text());today=(datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=5,minutes=30)).date()
 errors=[]
 for delta in range(7):
  d=today-datetime.timedelta(days=delta)
  if d.weekday()>4:continue
  if d.isoformat()<max(x['date'] for x in old):break
  url='https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_'+d.strftime('%Y%m%d')+'_F_0000.csv.zip'
  try:
   with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'CashProofAcademicPrototype/1.0'}),timeout=7) as f:
    if urllib.parse.urlparse(f.geturl()).hostname!='nsearchives.nseindia.com':raise ValueError('Unexpected archive host')
    data=f.read(4_000_001)
   if len(data)>4_000_000:raise ValueError('Archive too large')
   new=parse_bhavcopy(data,d.isoformat(),url);tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(new,indent=2));tmp.replace(p)
   return {'status':'retrieved','period':d.isoformat(),'source':url,'changes':[{ 'symbol':r['symbol'],'old':next(x['close'] for x in old if x['symbol']==r['symbol']),'new':r['close']} for r in new]}
  except Exception as e:errors.append(str(e))
 return {'status':'failed; dated snapshot retained','errors':errors}
