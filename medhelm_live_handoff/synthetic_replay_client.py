"""CI-only MedHELM replay Client. NEVER use as real-model evidence.

Returns deterministic reference fixtures for exactly one synthetic scenario
(case 0, seed 20261225), independently of the model; intended solely to test
MedHELM's native runner/adapter/client/metric path without API credentials.
"""
from __future__ import annotations
import json
import time
from helm.clients.client import Client
from helm.common.request import RequestResult,GeneratedOutput,Token
from role_handoff_pilot import make_cases
from test_role_handoff_pilot import expected_outputs

class SyntheticReplayClient(Client):
    def __init__(self,cache_config=None,model_name=None,tokenizer_name=None):
        del cache_config,model_name,tokenizer_name
        self.case=make_cases(1,20261225)[0]
        self.outputs=expected_outputs(self.case)

    def make_request(self,request):
        started=time.time()
        assert request.messages and len(request.messages)==2, "Missing isolated chat messages"
        received=request.messages[1]["content"]
        first="Original synthetic note:\n"+self.case["note"]
        if received==first:
            index=0
        else:
            index=next((i for i in range(1,6)
                        if received=="Only previous handoff:\n"+self.outputs[i-1]),None)
        if index is None:
            raise ValueError("Replay received unexpected or leaked conversation context")
        answer=self.outputs[index]
        return RequestResult(
            success=True,cached=False,request_time=time.time()-started,
            request_datetime=int(time.time()),embedding=[],
            completions=[GeneratedOutput(text=answer,logprob=0,
                                         tokens=[Token(text=answer,logprob=0)])],
        )
