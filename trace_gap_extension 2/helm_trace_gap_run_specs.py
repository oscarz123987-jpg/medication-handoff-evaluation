from dataclasses import replace
from helm.benchmark.run_spec import run_spec_function
from helm.benchmark.metrics.metric import MetricSpec
from helm_handoff_run_specs import get_handoff_spec
@run_spec_function('synthetic_medication_handoff_trace_gap')
def get_trace_gap_spec():
 base=get_handoff_spec()
 return replace(base,name='synthetic_medication_handoff_trace_gap',metric_specs=base.metric_specs+[MetricSpec(class_name='trace_gap_metric.FinalPassIntermediateFailureMetric')])
