"""Real-HELM class-contract smoke test; all six completions are synthetic fixtures.

Requires an installed MedHELM checkout on PYTHONPATH. No API credentials and no
paid model calls. This is not a medhelm-run CLI end-to-end test.
"""
import json
from types import SimpleNamespace

from helm.benchmark.adaptation.adapter_spec import AdapterSpec
from helm.common.request import Request, RequestResult, GeneratedOutput, Token
from medhelm_live_handoff.scenario import MedicationHandoffLiveScenario
from medhelm_live_handoff.adapter import build_request, MedicationHandoffLiveAdapter
from medhelm_live_handoff.client import MedicationHandoffLiveClient
from medhelm_live_handoff.metric import MedicationHandoffLiveMetric
from test_role_handoff_pilot import expected_outputs

class ReplayAutoClient:
    def __init__(self,expected):
        self.expected=expected
        self.requests=[]
    def make_request(self,req):
        assert isinstance(req,Request)
        self.requests.append(req)
        index=len(self.requests)-1
        raw=self.expected[index]
        return RequestResult(
            success=True,cached=False,completions=[
                GeneratedOutput(text=raw,logprob=0.0,tokens=[Token(text=raw,logprob=0.0)])
            ],embedding=[],
        )

def main():
    instances=MedicationHandoffLiveScenario(n_cases=1,seed=20261225).get_instances("")
    assert len(instances)==1
    instance=instances[0]
    assert "truth" in instance.extra_data
    spec=AdapterSpec(method="medication_handoff",model="openai/gpt-4.1-2025-04-14",
                     model_deployment="openai/gpt-4.1-2025-04-14")
    envelope=json.loads(instance.input.text)
    assert "truth" not in envelope and "source" not in envelope
    outer=build_request(instance,spec)
    assert outer.model_deployment=="handoff/harness"
    assert "truth" not in outer.prompt
    case={"truth":instance.extra_data["truth"]}
    expected=expected_outputs(case)
    fake=ReplayAutoClient(expected)
    result=MedicationHandoffLiveClient(auto_client=fake).make_request(outer)
    assert result.success, result.error
    assert len(fake.requests)==6
    payload=json.loads(result.completions[0].text)
    assert payload["outputs"]==expected
    assert "truth" not in result.completions[0].text
    for i in range(1,6):
        assert fake.requests[i].messages[1]["content"]=="Only previous handoff:\n"+expected[i-1]
        assert instance.input.text not in fake.requests[i].messages[1]["content"]
    request_state=SimpleNamespace(
        result=result,
        instance=instance,
    )
    stats=MedicationHandoffLiveMetric().evaluate_generation(spec,request_state,None,"")
    score_names={stat.name.name:stat.sum for stat in stats}
    assert score_names["handoff_execution_success"]==1
    assert score_names["handoff_strict_final_correct"]==1
    assert score_names["handoff_unscorable_stages"]==0
    print(json.dumps({"status":"PASS","framework":"actual_medhelm_classes",
                      "inner_requests":len(fake.requests),"named_metrics":sorted(score_names)},indent=2))

if __name__=="__main__":
    main()
