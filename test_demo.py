import unittest,copy,json
from demo import cases,verify,oracle,score,FIELDS
class DemoTests(unittest.TestCase):
 def test_twenty_independent_sources(self):
  rows=cases();self.assertEqual(len(rows),20);self.assertEqual(len({r['source']['drug'] for r in rows}),20)
 def test_verifier_matches_separate_oracle(self):
  for r in cases():
   for row in r['stages']:self.assertEqual(bool(verify(r['source'],row)),oracle(r['source'],row))
 def test_recovery_not_hidden_by_final(self):
  r=cases()[10];s=score(r['source'],r['stages']);self.assertTrue(s['early_catch']);self.assertTrue(s['recovered']);self.assertFalse(s['final_only_alarm'])
 def test_unit_equivalence(self):
  r=cases()[0];self.assertEqual(verify(r['source'],r['stages'][0]),[])
 def test_complete_source_control(self):
  rows=cases();scores=[score(r['source'],r['stages']) for r in rows];self.assertEqual(sum(s['any_stage_error'] for s in scores),10);self.assertEqual(sum(s['source_aware_alarm'] for s in scores),10);self.assertEqual(sum(s['false_alarm'] for s in scores),0)
 def test_bad_schema_and_nonfinite(self):
  r=cases()[0];self.assertTrue(verify(r['source'],{}));row=copy.deepcopy(r['source']);row['amount']='NaN';self.assertTrue(verify(r['source'],row))
 def test_prefix_invariance(self):
  r=cases()[10];before=verify(r['source'],r['stages'][0]);r['stages'][2]['drug']='FUTURE';self.assertEqual(before,verify(r['source'],r['stages'][0]))
if __name__=='__main__':unittest.main()
