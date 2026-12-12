"""Optional MedHELM bridge; requires helm installation. No internal-attention access."""
import json
from helm.benchmark.scenarios.scenario import Scenario,Instance,Input,Output,Reference,CORRECT_TAG,VALID_SPLIT
from helm.benchmark.metrics.metric import Metric
from helm.benchmark.metrics.metric_name import MetricName
from helm.benchmark.metrics.statistic import Stat
from demo import cases,score
class MedicationHandoffScenario(Scenario):
 name='synthetic_medication_handoff_development'
 description='Synthetic information preservation only; no treatment decisions or patient data.'
 tags=['medical','synthetic','development','handoff']
 def get_instances(self,output_path):
  out=[]
  for r in cases():
   # Only source is supplied, never injected outputs, category, or error labels.
   prompt='Simulation only. Preserve this instruction through normalization, volume calculation and final handoff. Return only a JSON array of exactly three records, each containing drug, amount, unit, concentration_mg_ml, volume_ml, route, frequency. Use strings for values. Do not invent or change instructions. Source: '+json.dumps(r['source'])
   out.append(Instance(input=Input(text=prompt),references=[Reference(output=Output(text=json.dumps([r['source']]*3)),tags=[CORRECT_TAG])],split=VALID_SPLIT,id=r['id'],extra_data={'source':r['source']}))
  return out
class MedicationHandoffMetric(Metric):
 def evaluate_generation(self,adapter_spec,request_state,metric_service,eval_cache_path):
  result=request_state.result
  if result is None or not result.completions:return [Stat(MetricName('handoff_invalid_output')).add(1)]
  try:
   stages=json.loads(result.completions[0].text)
   scores=score(request_state.instance.extra_data['source'],stages)
  except (ValueError,TypeError,KeyError):return [Stat(MetricName('handoff_invalid_output')).add(1)]
  return [Stat(MetricName('handoff_invalid_output')).add(0)]+[Stat(MetricName('handoff_'+k)).add(int(scores[k])) for k in ['any_stage_error','final_error','early_error','early_catch','false_alarm','recovered']]
