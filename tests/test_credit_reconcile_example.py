"""The public billing illustration must reject incomplete or misleading ledgers."""
import csv
import importlib.util
from pathlib import Path
import tempfile
import unittest

SCRIPT=Path(__file__).resolve().parents[1]/'docs/examples/2026-11-30/credit_reconcile.py'
spec=importlib.util.spec_from_file_location('credit_example',SCRIPT)
example=importlib.util.module_from_spec(spec);spec.loader.exec_module(example)

class CreditIllustrationTests(unittest.TestCase):
    def check(self,rows):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'ledger.csv'
            with p.open('w',newline='') as f:
                w=csv.writer(f);w.writerow(['kind','amount']);w.writerows(rows)
            return example.reconcile(p)
    def rows(self):
        return [('opening','0'),('purchased','0.1'),('granted','0.2'),('used','0'),('expired','0'),('refunded','0'),('closing','0.3')]
    def test_decimal_exactness_and_discrepancy(self):
        rows=self.rows();self.assertTrue(self.check(rows)['matches']);rows[-1]=('closing','0.4');r=self.check(rows);self.assertFalse(r['matches']);self.assertEqual(r['difference'],'0.1')
    def test_missing_and_duplicate_rows_are_not_treated_as_zero(self):
        rows=self.rows()
        for bad in (rows[:-1],rows+[rows[-1]]):
            with self.subTest(rows=bad), self.assertRaises(ValueError):self.check(bad)
    def test_nonfinite_and_negative_amounts_are_rejected(self):
        for amount in ('NaN','Infinity','-1'):
            rows=self.rows();rows[1]=('purchased',amount)
            with self.subTest(amount=amount), self.assertRaises(ValueError):self.check(rows)
