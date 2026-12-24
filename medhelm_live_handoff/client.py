"""One outer MedHELM request executes six isolated inner model calls.

Uses injected MedHELM AutoClient, not direct API keys; the chosen model deployment
is dispatched by MedHELM's own registry. The source reference is never sent to
this Client and each inner step sees ONLY its predecessor's raw output.
"""
from __future__ import annotations
import json
import time
from typing import Optional
from helm.clients.client import Client
from helm.common.request import ErrorFlags, GeneratedOutput, Request, RequestResult, Token
from role_handoff_pilot import prompt
from .protocol import HARNESS, check_envelope

class MedicationHandoffLiveClient(Client):
    def __init__(self, cache_config=None, model_name=None, tokenizer_name=None, auto_client=None):
        del cache_config, model_name, tokenizer_name
        self.auto_client=auto_client

    @staticmethod
    def _result(payload,started,success=True,error=None):
        content=json.dumps(payload,sort_keys=True)
        kwargs=dict(success=success,cached=False,request_time=time.time()-started,
                    request_datetime=int(time.time()),completions=[
                        GeneratedOutput(text=content,logprob=0,tokens=[Token(text=content,logprob=0)])
                    ],embedding=[])
        if not success:
            kwargs.update(error=str(error),error_flags=ErrorFlags(is_retriable=False,is_fatal=False))
        return RequestResult(**kwargs)

    def make_request(self,request):
        started=time.time()
        outputs=[]
        audit=[]
        try:
            envelope=check_envelope(request.prompt)
            if self.auto_client is None:
                raise ValueError("Live handoff client requires injected MedHELM AutoClient")
            model=envelope["evaluated_model"]
            deployment=envelope["evaluated_model_deployment"]
            for step in range(1,7):
                # Only stage 1 sees the source note; all subsequent stages receive
                # exactly the prior model's raw response (not previous system prompt).
                visible=envelope["note"] if step==1 else outputs[-1]
                messages=prompt(step,visible)
                request_inner=Request(
                    model=model,model_deployment=deployment,
                    messages=messages,temperature=0.0,
                    max_tokens=4096,num_completions=1,
                )
                response=self.auto_client.make_request(request_inner)
                if not response.success or len(response.completions)!=1:
                    raise RuntimeError(f"Inner stage {step} model call failed: {response.error}")
                text=response.completions[0].text
                if not isinstance(text,str):
                    raise ValueError(f"Inner stage {step} returned no text")
                outputs.append(text)
                audit.append({"stage":step,"name":("extract","normalize","reconcile",
                                                  "text_handoff","reconstruct","final_handoff")[step-1],
                              "model":model,"deployment":deployment})
            return self._result({
                "protocol":envelope["handoff_protocol"],"case_id":envelope["case_id"],
                "evaluated_model":model,"evaluated_model_deployment":deployment,
                "outputs":outputs,"stages":audit,"execution_complete":True,
            },started)
        except Exception as exc:
            # Execution failures are not scored as medication mistakes.
            # The outer request remains a failure, preserving partial outputs
            # for diagnosis without silently treating them as six full stages.
            return self._result({
                "execution_complete":False,"error_type":type(exc).__name__,
                "error_message":str(exc),"partial_outputs":outputs,
                "completed_stages":len(outputs),
            },started,success=False,error=exc)
