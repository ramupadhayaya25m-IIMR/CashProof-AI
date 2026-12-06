import unittest,json,html,io,zipfile,csv
from pathlib import Path
from copy import deepcopy
from engine import payload
from intelligence import fit_predict
from quarter import parse_quarter
from market import parse_bhavcopy
from discovery import candidate_links
from unittest.mock import patch
from refresh import ROOT
class FinalTests(unittest.TestCase):
 def test_model_reproducibility(self):
  p=payload();self.assertTrue(p['results']['CROMPTON']['ai']['flag']);self.assertFalse(p['results']['VGUARD']['ai']['flag']);self.assertEqual(p['results']['CROMPTON']['decision'],'Enhanced due diligence')
 def test_new_data_changes_model(self):
  p=payload();c=deepcopy(p['current']);c[0]['values_lakh']['PAT group']=-500000;self.assertGreater(fit_predict(p['prior'],c)['results']['HAVELLS']['distance'],p['results']['HAVELLS']['ai']['distance'])
 def test_quarter_fixture(self):
  r=payload()['quarter'][0];v=r['values_lakh'];meta={'NSE Symbol':r['symbol'],'Nature of report standalone or consolidated':r['basis'],'Description of presentation currency':'INR','Level of rounding used in financial results':'Lakhs','Reporting Quarter':'Second quarter','Date of end of reporting period':'30-09-2026'}
  pairs=[(k,[x]) for k,x in meta.items()]+[(label,[v['Quarter '+n],v['YTD '+n]]) for n,label in [('revenue','Revenue from operations'),('PAT','Total profit (loss) for period'),('PBT','Total profit before tax')]]
  txt='<table>'+''.join('<tr><td>'+html.escape(k)+'</td>'+''.join('<td>'+str(x)+'</td>' for x in cells)+'</tr>' for k,cells in pairs)+'</table>'
  self.assertEqual(parse_quarter(txt,r)['values_lakh'],v)
  with self.assertRaises(ValueError):parse_quarter(txt.replace('Consolidated','Standalone'),r)
 def test_bhavcopy_fixture(self):
  f=io.StringIO();w=csv.writer(f);w.writerow(['TckrSymb','SctySrs','TradDt','ClsPric']);
  for r in payload()['market']:w.writerow([r['symbol'],'EQ',r['date'],r['close']])
  z=io.BytesIO();
  with zipfile.ZipFile(z,'w') as zp:zp.writestr('fixture.csv',f.getvalue())
  self.assertEqual(len(parse_bhavcopy(z.getvalue(),'2026-12-04','test')),4)
  with self.assertRaises(ValueError):parse_bhavcopy(z.getvalue(),'2026-12-03','test')
 def test_discovery_allowlist(self):
  r=payload()['current'][0];data={'data':[{'symbol':'HAVELLS','ixbrl':r['source_url'],'qe_Date':'31-Mar-2026'},{'symbol':'HAVELLS','ixbrl':'https://example.com/fake.html'}]};self.assertEqual(len(candidate_links(data,'HAVELLS')),1)
if __name__=='__main__':unittest.main()

class PromotionTests(unittest.TestCase):
 def test_valid_revision_is_promoted_and_bad_basis_rejected(self):
  import tempfile,quarter
  from pathlib import Path
  from unittest.mock import patch
  r=payload()['quarter'][0];v=deepcopy(r['values_lakh']);v['Quarter revenue']+=1000;v['YTD revenue']+=1000
  meta={'NSE Symbol':r['symbol'],'Nature of report standalone or consolidated':r['basis'],'Description of presentation currency':'INR','Level of rounding used in financial results':'Lakhs','Reporting Quarter':'Second quarter','Date of end of reporting period':'30-09-2026'}
  pairs=[(k,[x]) for k,x in meta.items()]+[(label,[v['Quarter '+n],v['YTD '+n]]) for n,label in [('revenue','Revenue from operations'),('PAT','Total profit (loss) for period'),('PBT','Total profit before tax')]]
  txt='<table>'+''.join('<tr><td>'+html.escape(k)+'</td>'+''.join('<td>'+str(x)+'</td>' for x in cells)+'</tr>' for k,cells in pairs)+'</table>'
  candidate={'symbol':r['symbol'],'candidates':[{'period':'30-Sep-2026','basis':r['basis'],'url':'https://nsearchives.nseindia.com/corporate/ixbrl/INTEGRATED_FILING_INDAS_999999_23102026171833_iXBRL_WEB.html'}]}
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'quarter.json').write_text(json.dumps([r]));
   with patch.object(quarter,'ROOT',root),patch.object(quarter,'fetch',return_value=txt.replace('Consolidated','Standalone')):
    quarter.adopt_discovered([candidate]);self.assertEqual(json.loads((root/'quarter.json').read_text())[0],r)
   with patch.object(quarter,'ROOT',root),patch.object(quarter,'fetch',return_value=txt):
    log=quarter.adopt_discovered([candidate]);new=json.loads((root/'quarter.json').read_text())[0];self.assertEqual(new['values_lakh']['Quarter revenue'],v['Quarter revenue']);self.assertEqual(log[0]['status'],'new or revised interim adopted');self.assertTrue(list((root/'history').glob('*.json')))
