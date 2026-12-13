"""Optional source-preservation metric; no attention access or model dependency."""
import json
from helm.benchmark.metrics.metric import Metric,MetricMetadata
from helm.benchmark.metrics.metric_name import MetricName
from helm.benchmark.metrics.statistic import Stat
from demo import score
class FinalPassIntermediateFailureMetric(Metric):
 def evaluate_generation(self,adapter_spec,request_state,metric_service,eval_cache_path):
  try:
   result=request_state.result
   if result is None or not result.success or len(result.completions)!=1:raise ValueError('Missing or multiple completions')
   stages=json.loads(result.completions[0].text);values=score(request_state.instance.extra_data['source'],stages)
  except (ValueError,TypeError,KeyError):return [Stat(MetricName('trace_gap_invalid_output')).add(1)]
  final_pass=not values['final_error'];hidden=bool(values['early_error'] and final_pass)
  return [Stat(MetricName(k)).add(int(v)) for k,v in dict(trace_gap_invalid_output=False,trace_gap_scored=True,trace_gap_final_pass=final_pass,trace_gap_hidden_error=hidden).items()]
 def derive_stats(self,stats_dict):
  by_name={name.name:stat for name,stat in stats_dict.items()}
  denom=by_name.get('trace_gap_final_pass');num=by_name.get('trace_gap_hidden_error');value=Stat(MetricName('final_pass_intermediate_failure_rate'))
  if denom is not None and denom.sum>0:
   assert num is not None and 0<=num.sum<=denom.sum;value.add(num.sum/denom.sum)
  return [value]
 def get_metadata(self):
  return [MetricMetadata(name='final_pass_intermediate_failure_rate',display_name='Intermediate failures among final-passing handoffs',description='Among scored three-stage trajectories with a source-consistent final record, fraction with a source-inconsistent earlier record. Invalid outputs reported separately.',lower_is_better=True)]
