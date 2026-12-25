"""MedHELM outer adapter: route one case to an episode Client via handoff/harness."""
from __future__ import annotations
import json
from helm.benchmark.adaptation.adapters.in_context_learning_adapter import InContextLearningAdapter
from helm.benchmark.adaptation.request_state import RequestState
from helm.common.request import Request
from .protocol import HARNESS, PROTOCOL

def build_request(instance, spec):
    envelope=json.loads(instance.input.text)
    if envelope.get("handoff_protocol")!=PROTOCOL:
        raise ValueError("Unexpected handoff protocol")
    model=spec.model
    deployment=spec.model_deployment
    if not model or not deployment or deployment==HARNESS:
        raise ValueError("Set real model and model_deployment; do not use handoff/harness")
    envelope["evaluated_model"]=model
    envelope["evaluated_model_deployment"]=deployment
    return Request(
        model=model,model_deployment=HARNESS,
        prompt=json.dumps(envelope,sort_keys=True),
        num_completions=1,temperature=0.0,max_tokens=1,
        stop_sequences=[],random=spec.random,
    )

class MedicationHandoffLiveAdapter(InContextLearningAdapter):
    def generate_requests(self, eval_instance, train_trial_index, training_instances):
        del training_instances
        return [RequestState(
            instance=eval_instance,reference_index=None,request_mode=None,
            train_trial_index=train_trial_index,output_mapping=None,
            request=build_request(eval_instance,self.adapter_spec),
            result=None,num_train_instances=0,prompt_truncated=False,
        )]
