"""Feed authored fixtures through real HELM RequestState/Metric aggregation, no mock framework."""
import json,pathlib,dataclasses,importlib.metadata
from helm.common.request import Request,RequestResult,GeneratedOutput
from helm.benchmark.adaptation.request_state import RequestState
from helm.benchmark.adaptation.scenario_state import ScenarioState
from helm.benchmark.adaptation.common_adapter_specs import get_generation_adapter_spec
from medhelm_plugin import MedicationHandoffScenario,MedicationHandoffMetric
from demo import cases
D=pathlib.Path(__file__).resolve().parent

def state(instance,text):
 return RequestState(instance=instance,reference_index=None,request_mode=None,train_trial_index=0,output_mapping=None,request=Request(model='simple/model1',model_deployment='simple/model1',prompt=instance.input.text),result=RequestResult(success=True,embedding=[],completions=[GeneratedOutput(text=text,logprob=0,tokens=[])],cached=False),num_train_instances=0,prompt_truncated=False)

def main():
 instances=MedicationHandoffScenario().get_instances(str(D/'integration_output'));rows=cases();metric=MedicationHandoffMetric();spec=get_generation_adapter_spec(max_train_instances=0)
 requests=[state(i,json.dumps(r['stages'])) for i,r in zip(instances,rows)]
 result=metric.evaluate(ScenarioState(adapter_spec=spec,request_states=requests),metric_service=None,eval_cache_path=str(D/'integration_metric_cache'),parallelism=1)
 means={s.name.name:s.mean for s in result.aggregated_stats};totals={}
 for instance in result.per_instance_stats:
  for stat in instance.stats:totals[stat.name.name]=totals.get(stat.name.name,0)+stat.sum
 assert len(result.per_instance_stats)==20
 assert totals['handoff_any_stage_error']==10 and totals['handoff_final_error']==5 and totals['handoff_recovered']==5 and totals['handoff_early_catch']==10 and totals['handoff_false_alarm']==0 and totals['handoff_invalid_output']==0,totals
 invalid=metric.evaluate_generation(spec,state(instances[0],'not JSON'),None,'');assert invalid[0].sum==1
 assert all('fixture_category' not in i.input.text and 'provenance' not in i.input.text for i in instances)
 payload=dict(status='PASSED',medhelm_version=importlib.metadata.version('medhelm'),framework='real installed HELM scenario/request/metric/aggregation classes',fixtures=20,invalid_output_check=True,model_inference=False,attention_detector=False,reserved_data_accessed=False,aggregate_means=means,per_instance_totals=totals,per_instance=[dataclasses.asdict(s) for s in result.per_instance_stats])
 (D/'INTEGRATION_FIXTURE_RECEIPT.json').write_text(json.dumps(payload,indent=2)+'\n');print(json.dumps({k:v for k,v in payload.items() if k!='per_instance'},indent=2))
if __name__=='__main__':main()
