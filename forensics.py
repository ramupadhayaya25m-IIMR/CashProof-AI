"""Deterministic, explainable screening (not an LLM or fraud detector)."""
from datetime import date

def analyze(current, previous):
    if current['symbol']!=previous['symbol'] or current['basis']!=previous['basis']:
        raise ValueError('Company or reporting basis mismatch')
    if (date.fromisoformat(current['fy_end']).year-date.fromisoformat(previous['fy_end']).year)!=1:
        raise ValueError('Consecutive annual periods required')
    a,b=current['values_lakh'],previous['values_lakh']
    def div(x,y):
        return x/y if y>0 else None
    rev,prev=a['Revenue'],b['Revenue']; pat,cfo=a['PAT group'],a['CFO']
    if min(rev,prev,a['Assets'],b['Assets'],a['Current liabilities'],b['Current liabilities'])<=0:
        raise ValueError('Nonpositive required denominator')
    old_rec=div(b['Trade receivables current'],prev)
    m={'revenue_growth':rev/prev-1,'receivables_growth':div(a['Trade receivables current'],b['Trade receivables current']),
       'cfo_growth':div(cfo,b['CFO']),'cash_conversion':div(cfo,pat),'two_year_cash_conversion':div(cfo+b['CFO'],pat+b['PAT group']),
       'cfo_margin':cfo/rev,'current_ratio':a['Current assets']/a['Current liabilities'],'prior_current_ratio':b['Current assets']/b['Current liabilities'],
       'liabilities_assets':a['Liabilities']/a['Assets'],'turnover_change':rev/a['Assets']-prev/b['Assets'],
       'inventory_intensity_change':a['Inventory']/rev-b['Inventory']/prev,
       'receivables_index':div(a['Trade receivables current']/rev,old_rec) if old_rec is not None else None,
       'exceptional_expense_ratio':max(0,-a['Exceptional items signed'])/rev,'profit_cash_gap':(pat-cfo)/rev}
    for key in ['receivables_growth','cfo_growth']:
        if m[key] is not None:m[key]-=1
    audit=current.get('audit_declaration')
    signals=[('Cash-backed positive PAT',15,m['cash_conversion'] is not None and m['cash_conversion']>=1),
      ('Two-year positive PAT cash support',10,m['two_year_cash_conversion'] is not None and m['two_year_cash_conversion']>=1),
      ('Positive CFO',10,cfo>0),('CFO margin ≥5%',10,m['cfo_margin']>=.05),('Current ratio ≥1.5',7.5,m['current_ratio']>=1.5),
      ('Liabilities/assets ≤50%',7.5,m['liabilities_assets']<=.5),('Stable/improving turnover proxy',7.5,m['turnover_change']>=0),
      ('Stable/improving inventory intensity',7.5,m['inventory_intensity_change']<=0),
      ('Receivables intensity index ≤1.2',7.5,None if m['receivables_index'] is None else m['receivables_index']<=1.2),
      ('Exceptional expense <5%',7.5,m['exceptional_expense_ratio']<.05),('Unmodified audit declaration',5,None if audit is None else audit=='unmodified'),
      ('Detailed governance review',5,None)]
    lower=sum(w for _,w,p in signals if p is True); unknown=sum(w for _,w,p in signals if p is None)
    alerts=[]
    if pat<0 and cfo>0:
        alerts.append({'title':'Reported loss with positive operating cash flow','evidence':f'PAT ₹{pat/100:,.2f} cr; CFO ₹{cfo/100:,.2f} cr.','question':'Review impairment and exceptional-item notes, cash implications and recurrence.'})
    if m['exceptional_expense_ratio']>=.05:
        alerts.append({'title':'Material exceptional expense','evidence':f'{m["exceptional_expense_ratio"]:.2%} of revenue.','question':'Reconcile accounting treatment and distinguish recurring and nonrecurring charges.'})
    if m['receivables_index'] is not None and m['receivables_index']>1.2:
        alerts.append({'title':'Receivables outpacing sales','evidence':f'Revenue growth {m["revenue_growth"]:.2%}; receivables growth {m["receivables_growth"]:.2%}; index {m["receivables_index"]:.2f}x.','question':'Review receivables ageing, customer credit terms, returns, collection and revenue recognition.'})
    if m['inventory_intensity_change']>0 and m['profit_cash_gap']>0:
        alerts.append({'title':'Cash conversion and inventory pressure','evidence':f'Inventory intensity up {m["inventory_intensity_change"]:.2%}; profit-to-cash gap {m["profit_cash_gap"]:.2%} of revenue.','question':'Inspect inventory ageing, production plans and working capital movements.'})
    if m['liabilities_assets']>.5 and m['cfo_margin']<.05:
        alerts.append({'title':'Limited cash buffer relative to obligations','evidence':f'Liabilities/assets {m["liabilities_assets"]:.2%}; CFO margin {m["cfo_margin"]:.2%}.','question':'Review obligations, debt maturities, cash balances and seasonal financing needs.'})
    if pat<0 or m['exceptional_expense_ratio']>=.05 or audit=='review':decision='Enhanced due diligence'
    elif audit is None or m['receivables_index'] is None or m['receivables_index']>1.2 or cfo<0 or m['current_ratio']<1:decision='Investigate'
    elif lower>=80:decision='Standard due diligence'
    else:decision='Monitor'
    return {'metrics':m,'signals':[{'signal':n,'weight':w,'points':w if p is True else (None if p is None else 0)} for n,w,p in signals],
        'lower':lower,'upper':lower+unknown,'coverage':100-unknown,'decision':decision,'alerts':alerts,'source_urls':[current['source_url'],previous['source_url']]}
