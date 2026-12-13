import json,pathlib,unittest
from helm.common.request import Request,RequestResult,GeneratedOutput
from helm.benchmark.adaptation.request_state import RequestState
from helm.benchmark.adaptation.scenario_state import ScenarioState
from helm.benchmark.adaptation.common_adapter_specs import get_generation_adapter_spec
from medhelm_plugin import MedicationHandoffScenario
from trace_gap_metric import FinalPassIntermediateFailureMetric
from demo import cases
D=pathlib.Path(__file__).resolve().parent
def evaluate(rows,texts=None):
 instances=MedicationHandoffScenario().get_instances(str(D));requests=[]
 for i,(instance,row) in enumerate(zip(instances,rows)):
  text=texts[i] if texts else json.dumps(row['stages'])
  requests.append(RequestState(instance=instance,reference_index=None,request_mode=None,train_trial_index=0,output_mapping=None,request=Request(prompt=instance.input.text),result=RequestResult(success=True,embedding=[],completions=[GeneratedOutput(text=text,logprob=0,tokens=[])],cached=False),num_train_instances=0,prompt_truncated=False))
 return FinalPassIntermediateFailureMetric().evaluate(ScenarioState(adapter_spec=get_generation_adapter_spec(max_train_instances=0),request_states=requests),None,str(D/'metric_cache'),1)
class GapMetricTests(unittest.TestCase):
 def test_conditional_denominator(self):
  result=evaluate(cases());stats={s.name.name:s for s in result.aggregated_stats};self.assertAlmostEqual(stats['final_pass_intermediate_failure_rate'].mean,5/15);self.assertEqual(len(result.per_instance_stats),20)
 def test_all_invalid_undefined(self):
  result=evaluate(cases()[:1],['notJSON']);stats={s.name.name:s for s in result.aggregated_stats};self.assertEqual(stats['trace_gap_invalid_output'].mean,1);self.assertIsNone(stats['final_pass_intermediate_failure_rate'].mean)
 def test_clean_zero(self):
  result=evaluate(cases()[:10]);stats={s.name.name:s for s in result.aggregated_stats};self.assertEqual(stats['final_pass_intermediate_failure_rate'].mean,0)
 def test_fixture_provenance(self):self.assertTrue(all(r['provenance']=='authored_injected_fixture_not_model_output' for r in cases()))
if __name__=='__main__':unittest.main()
