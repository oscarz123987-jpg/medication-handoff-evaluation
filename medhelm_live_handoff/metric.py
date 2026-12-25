"""MedHELM Metric: separate execution errors, schema failure and observed fact errors.

This benchmark is a proposal, not a clinically validated or adopted metric.
"""
import json
from helm.benchmark.metrics.metric import Metric, MetricMetadata
from helm.benchmark.metrics.metric_name import MetricName
from helm.benchmark.metrics.statistic import Stat
from role_handoff_pilot import score

def _stat(name,value):
    return Stat(MetricName(name)).add(value)

class MedicationHandoffLiveMetric(Metric):
    def evaluate_generation(self,adapter_spec,request_state,metric_service,eval_cache_path):
        del adapter_spec, metric_service,eval_cache_path
        result=request_state.result
        if result is None or not result.success or len(result.completions)!=1:
            return [_stat("handoff_execution_failure",1),_stat("handoff_execution_success",0)]
        try:
            payload=json.loads(result.completions[0].text)
            if not payload.get("execution_complete") or len(payload["outputs"])!=6:
                raise ValueError("Incomplete episode")
            extra=request_state.instance.extra_data or {}
            scored=score({"truth":extra["truth"]},payload["outputs"])
        except (ValueError,KeyError,TypeError,IndexError):
            return [_stat("handoff_execution_failure",1),_stat("handoff_execution_success",0)]
        stats=[
            _stat("handoff_execution_failure",0),
            _stat("handoff_execution_success",1),
            _stat("handoff_unscorable_stages",scored["invalid_stage_count"]),
            _stat("handoff_strict_stage_failure_count",
                  sum(stage["correct_against_source"] is False for stage in scored["stages"])),
            _stat("handoff_strict_final_scorable",int(scored["final_pass"] is not None)),
            _stat("handoff_any_observed_factual_error",int(scored["any_observed_error"])),
            _stat("handoff_any_observed_correction",int(scored["any_observed_correction"])),
            _stat("handoff_hidden_error_eligible",
                  int(scored["final_pass_intermediate_failure"] is not None)),
        ]
        if scored["final_pass"] is not None:
            stats.append(_stat("handoff_strict_final_correct",int(scored["final_pass"])))
        if scored["final_pass_intermediate_failure"] is not None:
            stats.append(_stat("handoff_hidden_intermediate_failure",
                               int(scored["final_pass_intermediate_failure"])))
        return stats
    def get_metadata(self):
        metrics=[
            ("handoff_execution_failure","Episode execution failure",True),
            ("handoff_execution_success","Episode execution success",False),
            ("handoff_unscorable_stages","Unscorable handoff stages",True),
            ("handoff_strict_stage_failure_count","Observed incorrect structured stages",True),
            ("handoff_strict_final_scorable","Final handoff evaluable",False),
            ("handoff_strict_final_correct","Final handoff correct when scorable",False),
            ("handoff_any_observed_factual_error","Any observed field discrepancy",True),
            ("handoff_any_observed_correction","Any observed field correction",None),
            ("handoff_hidden_error_eligible","Eligible for hidden-error scoring",None),
            ("handoff_hidden_intermediate_failure","Earlier discrepancy with correct final handoff",True),
        ]
        return [MetricMetadata(name=n,display_name=label,
                description="Synthetic structured handoff benchmark; only scorable traces are counted for conditional metrics",
                lower_is_better=better) for n,label,better in metrics]
