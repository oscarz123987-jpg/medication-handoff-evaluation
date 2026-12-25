"""Opt-in guarded MedHELM client candidate; NOT the frozen original experiment.

One model call per accepted stage, with at most one retry per rejected
stage (up to 12 total calls per 6-stage episode). Source truth is NOT supplied
to this client; it holds only the original synthetic note for stage 1 and
successive accepted stage text thereafter. Rejected completions never enter
the next stage. Result records attempts and validated corrections explicitly.

Not registered as a default MedHELM deployment; evaluate as separate arm.
"""
from __future__ import annotations

import json
import time

from helm.common.request import Request
from role_handoff_pilot import prompt
from medhelm_handoff_guardrail import GuardrailRejection, HandoffGuardrail
from .client import MedicationHandoffLiveClient
from .protocol import check_envelope


class MedicationHandoffGuardedClient(MedicationHandoffLiveClient):
    def make_request(self, request):
        started=time.time()
        gate=HandoffGuardrail()
        attempted=[]
        outputs=[]
        try:
            env=check_envelope(request.prompt)
            if self.auto_client is None:
                raise ValueError("Requires injected MedHELM AutoClient")
            model=env["evaluated_model"]
            deployment=env["evaluated_model_deployment"]
            max_retries=1
            for stage in range(1,7):
                visible=env["note"] if stage==1 else outputs[-1]
                reason=None
                accepted=False
                for attempt in range(max_retries+1):
                    messages=prompt(stage,visible)
                    if attempt:
                        # Error feedback is a structural field/contract description
                        # derived solely from model outputs, NEVER ground-truth values.
                        messages[0]["content"] += (
                            " Previous response was rejected by a deterministic "
                            "schema/integrity gate. Regenerate from ONLY the "
                            "user-provided previous handoff, preserving all facts. "
                            "Gate reason: " + str(reason)
                        )
                    if attempt and stage == 5 and gate.last is not None:
                        # Stage 4's accepted labeled text includes the stable
                        # record IDs. Supplying those IDs again is redundant
                        # information from prior model output, NOT a source
                        # reference or a hidden answer.
                        prior = gate.last["structured"]
                        current_ids = [record["id"] for record in prior["current"]]
                        historical_ids = [record["id"] for record in prior["historical"]]
                        messages[0]["content"] += (
                            " Stage 5 identity contract: output one JSON object "
                            "with arrays current and historical. Every record MUST "
                            "have an explicit id field (not inferred by order). "
                            "Required current IDs from the accepted previous "
                            "handoff: " + json.dumps(current_ids) +
                            ". Required historical IDs from the accepted previous "
                            "handoff: " + json.dumps(historical_ids) +
                            ". Use each ID exactly once in the appropriate group; "
                            "copy corresponding values only from the preceding "
                            "handoff text. If unable to preserve identities and "
                            "values, do not invent missing facts."
                        )
                    inner=Request(
                        model=model,model_deployment=deployment,
                        messages=messages,temperature=0.0,
                        max_tokens=4096,num_completions=1
                    )
                    response=self.auto_client.make_request(inner)
                    if not response.success or len(response.completions)!=1:
                        raise RuntimeError(
                            f"Stage {stage} attempt {attempt+1} model call failed: {response.error}"
                        )
                    raw=response.completions[0].text
                    if not isinstance(raw,str):
                        raise ValueError("Missing text output")
                    item={"stage":stage,"attempt":attempt+1,
                          "raw_output":raw,"accepted":False}
                    attempted.append(item)
                    try:
                        passed=gate.accept(stage,raw)
                    except GuardrailRejection as exc:
                        reason=str(exc)
                        item["reason"]=reason
                        continue
                    item["accepted"]=True
                    item["deterministic_repairs"]=gate.last["actions"]
                    outputs.append(passed)
                    accepted=True
                    break
                if not accepted:
                    raise GuardrailRejection(
                        f"Stage {stage} rejected after {max_retries+1} attempts: {reason}"
                    )
            return self._result({
                "protocol":env["handoff_protocol"],
                "case_id":env["case_id"],
                "evaluated_model":model,
                "evaluated_model_deployment":deployment,
                "outputs":outputs,
                "attempts":attempted,
                "guard_events":gate.events,
                "model_call_count":len(attempted),
                "policy":"guarded_stagewise_validation_v1",
                "execution_complete":True,
            },started)
        except Exception as exc:
            return self._result({
                "execution_complete":False,
                "policy":"guarded_stagewise_validation_v1",
                "completed_stages":len(outputs),
                "partial_outputs":outputs,
                "attempts":attempted,
                "guard_events":gate.events,
                "model_call_count":len(attempted),
                "error_type":type(exc).__name__,
                "error_message":str(exc),
            },started,success=False,error=exc)
