import unittest, json, html
from refresh import ROOT, LABELS, parse, validate
def fixture(row):
    # Synthetic layout built from transcribed official values, not downloaded source HTML.
    meta={'NSE Symbol':row['symbol'],'Nature of report standalone or consolidated':row['basis'],
          'Level of rounding used in financial results':'Lakhs','Description of presentation currency':'INR',
          'Reporting Quarter':'Fourth quarter','Date of end of financial year':'31-03-2026',
          'Whether results are audited or unaudited for the Year to date for current period ended/year ended':'Audited'}
    pairs=list(meta.items())+[(label,str(row['values_lakh'][key])) for key,label in LABELS.items()]
    return '<table>'+''.join('<tr><td>'+html.escape(k)+'</td><td>'+html.escape(v)+'</td></tr>' for k,v in pairs)+'</table>'
class Tests(unittest.TestCase):
    def setUp(self):self.rows=json.loads((ROOT/'snapshot.json').read_text())
    def test_seed_bridges_and_parse(self):
        for row in self.rows:
            validate(row['values_lakh'])
            self.assertEqual(parse(fixture(row),row)['values_lakh'],row['values_lakh'])
    def test_bad_bridge_rejected(self):
        row=self.rows[0]
        row['values_lakh']['CFO']+=1000
        with self.assertRaises(ValueError):parse(fixture(row),row)
    def test_wrong_basis_rejected(self):
        row=self.rows[0]
        with self.assertRaises(ValueError):parse(fixture(row).replace('Consolidated','Standalone'),row)
    def test_changed_valid_data(self):
        row=self.rows[0]
        old=row['values_lakh']['CFO']
        row['values_lakh']['CFO']+=100
        row['values_lakh']['CFI']-=100
        self.assertEqual(parse(fixture(row),row)['values_lakh']['CFO'],old+100)
if __name__=='__main__':unittest.main()
