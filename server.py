"""CashProof AI web service: bounded asynchronous refresh with clear per-source status."""
import json, os, threading, datetime, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from concurrent.futures import ThreadPoolExecutor
from refresh import ROOT, refresh
from quarter import refresh_quarters, adopt_discovered
from market import refresh_market
from discovery import discover
from engine import payload, csv_data
from bharatstock import refresh_provider, summaries

LOCK = threading.Lock()
STATE_LOCK = threading.Lock()
STATE = {'status': 'Seed snapshot loaded; no live refresh attempted in this process'}
COOLDOWN = 21600
SYMBOLS = ('HAVELLS','CROMPTON','VGUARD','ORIENTELEC')

def now(): return datetime.datetime.now(datetime.timezone.utc)
def status():
    with STATE_LOCK: return dict(STATE)
def safe(fn):
    try: return fn()
    except Exception as e: return {'status': 'failed; inspect retained data', 'error': str(e)}
def update():
    if not LOCK.acquire(blocking=False): return status()
    try:
        stamp = now().isoformat()
        with STATE_LOCK: STATE.update(status='Refresh running', attempt_utc=stamp, running=True)
        if os.environ.get('BHARATSTOCK_API_KEY','').strip():
            results=refresh_provider()
            results.update(attempt_utc=stamp, completed_utc=now().isoformat(),running=False)
            with STATE_LOCK: STATE.clear(); STATE.update(results)
            (ROOT/'last_refresh.json').write_text(json.dumps(results,indent=2))
            return results
        with ThreadPoolExecutor(max_workers=7) as pool:
            a = pool.submit(safe, refresh); q = pool.submit(safe, refresh_quarters); m = pool.submit(safe, refresh_market)
            d = [pool.submit(safe, lambda s=s: discover(s)) for s in SYMBOLS]
            results = {'attempt_utc':stamp, 'annual':a.result(), 'interim':q.result(), 'market':m.result(), 'discovery':[f.result() for f in d]}
        results['interim_promotion'] = safe(lambda: adopt_discovered(results['discovery']))
        annual = results['annual'] if isinstance(results['annual'],list) else []
        interim = results['interim'] if isinstance(results['interim'],list) else []
        verified = sum(r.get('status')=='retrieved' for r in annual+interim)
        market_ok = results['market'].get('status')=='retrieved'
        promoted = results['interim_promotion'] if isinstance(results['interim_promotion'],list) else []
        changed = sum(r.get('status')=='new or revised interim adopted' for r in promoted)
        results.update(running=False, completed_utc=now().isoformat(), verified_filing_retrievals=verified, market_retrieved=market_ok, new_or_revised_interim=changed,
                       status=f'Refresh complete: {verified}/8 known filings retrieved; market close {"retrieved" if market_ok else "snapshot retained"}; {changed} interim updates adopted')
        with STATE_LOCK: STATE.update(results)
        (ROOT/'last_refresh.json').write_text(json.dumps(results,indent=2))
        return results
    except Exception as e:
        with STATE_LOCK: STATE.update(status='Refresh failed; inspect retained data', error=str(e), running=False)
        return status()
    finally: LOCK.release()

def start_refresh():
    # Claim the cooldown atomically before launching a worker. No long HTTP request.
    with STATE_LOCK:
        if STATE.get('running'): return dict(STATE)
        last=STATE.get('attempt_utc')
        if last and (now()-datetime.datetime.fromisoformat(last)).total_seconds()<COOLDOWN:
            return dict(STATE, message='Refresh cooldown: latest attempt shown')
        STATE.update(status='Refresh queued', running=True, attempt_utc=now().isoformat())
    threading.Thread(target=update,daemon=True).start()
    return status()

class Handler(BaseHTTPRequestHandler):
    def send(self,data,ctype='application/json',code=200,name=None):
        self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(data)))
        if name:self.send_header('Content-Disposition',f'attachment; filename="{name}"')
        self.end_headers();self.wfile.write(data)
    def js(self,obj,code=200): self.send(json.dumps(obj).encode(),code=code)
    def do_GET(self):
        try:
            if self.path=='/':self.send((ROOT/'dashboard.html').read_bytes(),'text/html; charset=utf-8')
            elif self.path=='/api/data':self.js(dict(payload(),provider_annual=summaries()))
            elif self.path=='/api/status':self.js(status())
            elif self.path=='/api/export':self.send(csv_data(payload()).encode('utf-8'),'text/csv; charset=utf-8',name='cashproof_official_data.csv')
            elif self.path=='/health':self.js({'status':'ok'})
            else:self.js({'error':'Not found'},404)
        except Exception as e:self.js({'error':str(e)},500)
    def do_POST(self):
        if self.path!='/api/refresh':self.js({'error':'Not found'},404);return
        self.js(start_refresh(),202)

def scheduler():
    # Refresh immediately on startup/wake, then every six hours while the instance runs.
    start_refresh()
    while True:
        time.sleep(21600)
        start_refresh()

if __name__=='__main__':
    if os.environ.get('ENABLE_AUTO_REFRESH','0')=='1':threading.Thread(target=scheduler,daemon=True).start()
    host=os.environ.get('HOST','127.0.0.1');port=int(os.environ.get('PORT','8000'))
    print(f'CashProof AI: http://{host}:{port}',flush=True)
    ThreadingHTTPServer((host,port),Handler).serve_forever()
