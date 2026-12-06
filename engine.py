import json,csv,io
from refresh import ROOT,validate
from forensics import analyze
from intelligence import fit_predict

def payload():
 current=json.loads((ROOT/'snapshot.json').read_text());prior=json.loads((ROOT/'prior.json').read_text());quarter=json.loads((ROOT/'quarter.json').read_text()); prev={r['symbol']:r for r in prior}; ai=fit_predict(prior,current)
 results={}
 for r in current:
  validate(r['values_lakh']);sym=r['symbol'];p=prev[sym]; x=analyze(r,p);v=r['values_lakh']; b=p['values_lakh'];x['ai']=ai['results'][sym]
  x['extra']={'net_margin':v['PAT group']/v['Revenue'],'quick_ratio':(v['Current assets']-v['Inventory'])/v['Current liabilities'],'working_capital':v['Current assets']-v['Current liabilities'],'roa':v['PAT group']/((v['Assets']+b['Assets'])/2),'accrual_assets':(v['PAT group']-v['CFO'])/v['Assets'],'cashflow_change':v['CFO']+v['CFI']+v['CFF']+v['FX effect'],'dso_proxy':365*v['Trade receivables current']/v['Revenue']}
  subset=[v['PAT group']>0,v['CFO']>0,v['CFO']>v['PAT group'],x['metrics']['current_ratio']>x['metrics']['prior_current_ratio']]
  x['models']={'piotroski_subset':sum(subset),'piotroski_coverage':4,'beneish_sgi':v['Revenue']/b['Revenue'],'receivables_index_proxy':x['metrics']['receivables_index'],'accrual_proxy':x['extra']['accrual_assets'],'altman_status':'Not scored: verified retained earnings and fiscal-year market capitalization unavailable','beneish_status':'Not scored: exact cost classification, SG&A, receivables and depreciation definitions not fully validated'}
  results[sym]=x
 return {'current':current,'prior':prior,'quarter':quarter,'market':json.loads((ROOT/'market.json').read_text()),'results':results,'ml':{k:v for k,v in ai.items() if k!='results'}}

def csv_data(data):
 s=io.StringIO(); w=csv.writer(s);w.writerow(['symbol','basis','period','field','value_lakh','source_url','source_status'])
 for r in data['prior']+data['current']+data['quarter']:
  for k,v in r['values_lakh'].items():w.writerow([r['symbol'],r['basis'],r.get('fy_end',r.get('period_end')),k,v,r['source_url'],r.get('source_status','Official NSE filing; manually transcribed')])
 return s.getvalue()
if __name__=='__main__':
 p=payload();(ROOT/'dashboard_data.json').write_text(json.dumps(p,indent=2));(ROOT/'official_data.csv').write_text(csv_data(p));print([(k,round(v['ai']['distance'],2),v['ai']['flag']) for k,v in p['results'].items()])
