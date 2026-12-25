"""Offline HELM-stub integration checks for candidate stagewise guarded client."""
import importlib
import json
import sys
import types
import unittest
from unittest.mock import patch

from medhelm_live_handoff.protocol import PROTOCOL
from role_handoff_pilot import make_cases
from test_role_handoff_pilot import expected_outputs

class Stub:
    def __init__(self,**kw): self.__dict__.update(kw)


def guarded_class():
    fake={}
    for name in ("helm","helm.clients","helm.clients.client","helm.common","helm.common.request"):
        module=types.ModuleType(name)
        if name in ("helm","helm.clients","helm.common"):module.__path__=[]
        fake[name]=module
    fake["helm.clients.client"].Client=object
    for item in ("ErrorFlags","GeneratedOutput","Request","RequestResult","Token"):
        setattr(fake["helm.common.request"],item,Stub)
    with patch.dict(sys.modules,fake):
        sys.modules.pop("medhelm_live_handoff.client",None)
        sys.modules.pop("medhelm_live_handoff.guarded_client",None)
        candidate=importlib.import_module("medhelm_live_handoff.guarded_client")
    return candidate.MedicationHandoffGuardedClient


class RecordedFake:
    def __init__(self,outputs):
        self.outputs=list(outputs)
        self.requests=[]
    def make_request(self,request):
        self.requests.append(request)
        if not self.outputs:
            raise AssertionError("Unexpected extra model call")
        return Stub(success=True,error=None,completions=[Stub(text=self.outputs.pop(0))])


class Tests(unittest.TestCase):
    def setUp(self):
        self.case=make_cases(1,20261225)[0]
        self.outputs=expected_outputs(self.case)
        self.req=Stub(prompt=json.dumps({
            "handoff_protocol":PROTOCOL,"case_id":self.case["case_id"],
            "note":self.case["note"],"evaluated_model":"test/fake",
            "evaluated_model_deployment":"test/fake"
        }))

    def test_six_clean_calls(self):
        cls=guarded_class()
        client=RecordedFake(self.outputs)
        reply=cls(auto_client=client).make_request(self.req)
        self.assertTrue(reply.success)
        body=json.loads(reply.completions[0].text)
        self.assertEqual(body["model_call_count"],6)
        self.assertEqual(len(body["outputs"]),6)
        self.assertEqual(body["guard_events"],[])
        for i in range(1,6):
            self.assertNotIn(self.case["note"],client.requests[i].messages[1]["content"])

    def test_wrong_stage2_volume_is_repaired_without_retry_or_reference_leak(self):
        cls=guarded_class()
        responses=list(self.outputs)
        original=json.loads(responses[1])
        original["current"][0]["ml_per_dose"]="99999"
        responses[1]=json.dumps(original)
        client=RecordedFake(responses)
        body=json.loads(cls(auto_client=client).make_request(self.req).completions[0].text)
        self.assertTrue(body["execution_complete"])
        self.assertEqual(body["model_call_count"],6)
        self.assertTrue(any(e["event"]=="deterministic_repair" for e in body["guard_events"]))
        self.assertNotIn("99999",body["outputs"][1])

    def test_invalid_stage2_retried_with_same_prior_input(self):
        cls=guarded_class()
        outputs=list(self.outputs)
        invalid=json.loads(outputs[1])
        invalid["current"][0].pop("id")
        outputs.insert(1,json.dumps(invalid))
        client=RecordedFake(outputs)
        body=json.loads(cls(auto_client=client).make_request(self.req).completions[0].text)
        self.assertTrue(body["execution_complete"])
        self.assertEqual(body["model_call_count"],7)
        self.assertFalse(body["attempts"][1]["accepted"])
        self.assertTrue(body["attempts"][2]["accepted"])
        self.assertEqual(
            client.requests[1].messages[1]["content"],
            client.requests[2].messages[1]["content"]
        )
        self.assertIn("Gate reason:",client.requests[2].messages[0]["content"])
        self.assertNotIn(self.case["note"],client.requests[2].messages[1]["content"])

    def test_stage5_identity_loss_retried_before_final(self):
        """A corrupted reconstruction is not allowed to poison the final call."""
        cls=guarded_class()
        outputs=list(self.outputs)
        invalid=json.loads(outputs[4])
        invalid["current"][0].pop("id")
        invalid["current"][0]["drug"]="INVENTED-DRUG"
        outputs.insert(4,json.dumps(invalid))
        client=RecordedFake(outputs)
        response=cls(auto_client=client).make_request(self.req)
        self.assertTrue(response.success)
        body=json.loads(response.completions[0].text)
        self.assertEqual(body["model_call_count"],7)
        self.assertEqual(body["attempts"][4]["stage"],5)
        self.assertFalse(body["attempts"][4]["accepted"])
        self.assertTrue(body["attempts"][5]["accepted"])
        # Source of the IDs is solely stage-4 accepted text, not the hidden
        # synthetic reference. The retry must call out both required groups.
        retry_system=client.requests[5].messages[0]["content"]
        self.assertIn("Stage 5 identity contract:",retry_system)
        for group in ("current","historical"):
            for record in self.case["source"][group]:
                self.assertIn(record["id"],retry_system)
        self.assertNotIn(self.case["note"],client.requests[5].messages[1]["content"])
        self.assertTrue(body["execution_complete"])
        self.assertEqual(body["outputs"][-1],json.dumps(json.loads(self.outputs[5]),sort_keys=True))
        # The stage-6 user message must derive from the accepted retry, not
        # the rejected/identity-less stage-5 completion.
        self.assertEqual(
            client.requests[6].messages[1]["content"],
            "Only previous handoff:\n"+body["outputs"][4]
        )

    def test_missing_ids_recovered_without_retry_using_prior_handoff(self):
        cls=guarded_class()
        outputs=list(self.outputs)
        invalid=json.loads(outputs[4])
        for group in ("current","historical"):
            for row in invalid[group]:
                row.pop("id")
        outputs[4]=json.dumps(invalid)
        client=RecordedFake(outputs)
        result=cls(auto_client=client).make_request(self.req)
        self.assertTrue(result.success)
        body=json.loads(result.completions[0].text)
        self.assertEqual(body["model_call_count"],6)
        self.assertTrue(any(e.get("repair_method")=="unique_prior_fingerprint"
                            for e in body["guard_events"]))
        self.assertEqual(len(json.loads(body["outputs"][4])["current"]),
                         len(self.case["source"]["current"]))
        self.assertIn('"id"',body["outputs"][4])

    def test_two_invalid_stage2_attempts_abort_not_invent_success(self):
        cls=guarded_class()
        outputs=list(self.outputs)
        invalid=json.loads(outputs[1])
        invalid["current"][0].pop("id")
        outputs[1]=json.dumps(invalid)
        outputs.insert(2,json.dumps(invalid))
        client=RecordedFake(outputs)
        answer=cls(auto_client=client).make_request(self.req)
        self.assertFalse(answer.success)
        body=json.loads(answer.completions[0].text)
        self.assertFalse(body["execution_complete"])
        self.assertEqual(body["completed_stages"],1)
        self.assertEqual(body["model_call_count"],3)
        self.assertNotIn("truth",json.dumps(body))

if __name__=="__main__":
    unittest.main()
