"""Auditable unsupervised nearest-neighbour novelty screen.
Train on four FY25 peer observations; no learned fraud labels; exploratory only.
Uses robust scale from baseline IQR; floor protects against zero or tiny scale.
"""
import math, statistics
FEATURES=['Net margin','CFO margin','Receivables / sales','Inventory / sales','Current ratio','Sales / assets']
FLOORS=[.025,.025,.025,.025,.25,.25]
def features(r):
 a=r['values_lakh']; rev=a['Revenue']
 return [a['PAT group']/rev,a['CFO']/rev,a['Trade receivables current']/rev,a['Inventory']/rev,a['Current assets']/a['Current liabilities'],rev/a['Assets']]
def fit_predict(prior,current):
 train=[features(r) for r in prior]
 center=[statistics.median(c) for c in zip(*train)]
 scale=[max(statistics.quantiles(c,n=4,method='inclusive')[2]-statistics.quantiles(c,n=4,method='inclusive')[0],f) for c,f in zip(zip(*train),FLOORS)]
 def dist(a,b):return math.sqrt(sum(((x-y)/s)**2 for x,y,s in zip(a,b,scale)))
 loo=[min(dist(a,b) for j,b in enumerate(train) if j!=i) for i,a in enumerate(train)]
 threshold=max(loo)
 out={}
 for r in current:
  x=features(r); d=[dist(x,b) for b in train]; i=min(range(len(d)),key=d.__getitem__)
  contributions=[((a-b)/s)**2 for a,b,s in zip(x,train[i],scale)]
  order=sorted(range(len(x)),key=lambda j:contributions[j],reverse=True)
  out[r['symbol']]={'distance':d[i],'threshold':threshold,'flag':d[i]>threshold,'nearest':prior[i]['symbol'],'drivers':[{'feature':FEATURES[j],'actual':x[j],'baseline':train[i][j],'squared_distance':contributions[j]} for j in order], 'training_n':len(train)}
 return {'features':FEATURES,'scale':scale,'center':center,'loo_distances':loo,'threshold':threshold,'results':out}
