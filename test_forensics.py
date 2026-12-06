import unittest,json
from copy import deepcopy
from pathlib import Path
from forensics import analyze
ROOT=Path(__file__).parent
class Tests(unittest.TestCase):
    def setUp(self):
        self.current=json.loads((ROOT/'snapshot.json').read_text()); self.prior=json.loads((ROOT/'prior.json').read_text())
    def test_workbook_parity(self):
        for c,p,score in zip(self.current,self.prior,[55,57.5,87.5,70]):
            a=analyze(c,p);self.assertEqual(a['lower'],score);self.assertEqual(a['upper'],score+5);self.assertEqual(a['coverage'],95)
    def test_loss_override(self):
        a=analyze(self.current[1],self.prior[1]);self.assertEqual(a['decision'],'Enhanced due diligence');self.assertEqual(len(a['alerts']),3)
    def test_missing_audit(self):
        c=deepcopy(self.current[0]);c.pop('audit_declaration');a=analyze(c,self.prior[0]);self.assertEqual(a['coverage'],90);self.assertEqual(a['decision'],'Investigate')
    def test_changed_cash(self):
        c=deepcopy(self.current[0]);c['values_lakh']['CFO']+=20000;a=analyze(c,self.prior[0]);self.assertGreater(a['lower'],55)
    def test_mismatch(self):
        with self.assertRaises(ValueError):analyze(self.current[0],self.prior[1])
if __name__=='__main__':unittest.main()
