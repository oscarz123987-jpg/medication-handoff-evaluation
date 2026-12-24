"""Offline harness tests with narrow HELM type stubs; not an actual MedHELM run."""
import importlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from medhelm_live_handoff.protocol import PROTOCOL,HARNESS,check_envelope
from medhelm_live_handoff.registration import install
from role_handoff_pilot import make_cases
from test_role_handoff_pilot import expected_outputs

class Obj:
    def __init__(self,**kw):self.__dict__.update(kw)

def load_client_with_stub_helm():
    # Isolate fake HELM types so this module can be tested without MedHELM itself.
    modules={}
    for name in ("helm","helm.clients","helm.clients.client","helm.common","helm.common.request"):
        m=types.ModuleType(name)
        if name in ("helm","helm.clients","helm.common"):m.__path__=[]
        modules[name]=m
    modules["helm.clients.client"].Client=object
    for name in ("ErrorFlags","GeneratedOutput","Request","RequestResult","Token"):
        setattr(modules["helm.common.request"],name,Obj)
    with patch.dict(sys.modules,modules):
        sys.modules.pop("medhelm_live_handoff.client",None)
        client=importlib.import_module("medhelm_live_handoff.client")
    return client

class FakeAutoClient:
    def __init__(self,outputs,fail_at=None):
        self.outputs=outputs
        self.fail_at=fail_at
        self.calls=[]
    def make_request(self,request):
        self.calls.append(request)
        index=len(self.calls)-1
        if self.fail_at==index:
            return Obj(success=False,error="synthetic transport error",completions=[])
        return Obj(success=True,error=None,completions=[Obj(text=self.outputs[index])])

class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.case=make_cases(1,811)[0]
        self.envelope=dict(handoff_protocol=PROTOCOL,case_id=self.case["case_id"],
                           note=self.case["note"],evaluated_model="openai/test-model",
                           evaluated_model_deployment="openai/test-model")

    def test_contract_rejects_harness_loop_and_missing_note(self):
        self.assertEqual(check_envelope(self.envelope),self.envelope)
        with self.assertRaises(ValueError):
            check_envelope(dict(self.envelope,evaluated_model_deployment=HARNESS))
        with self.assertRaises(ValueError):
            check_envelope(dict(self.envelope,note=""))

    def test_nested_requests_share_only_previous_raw_completion(self):
        module=load_client_with_stub_helm()
        outputs=expected_outputs(self.case)
        fake=FakeAutoClient(outputs)
        client=module.MedicationHandoffLiveClient(auto_client=fake)
        result=client.make_request(Obj(prompt=json.dumps(self.envelope)))
        self.assertTrue(result.success)
        envelope=json.loads(result.completions[0].text)
        self.assertTrue(envelope["execution_complete"])
        self.assertEqual(envelope["outputs"],outputs)
        self.assertEqual(len(fake.calls),6)
        self.assertIn(self.case["note"],fake.calls[0].messages[1]["content"])
        for index in range(1,6):
            self.assertEqual(fake.calls[index].messages[1]["content"],
                             "Only previous handoff:\n"+outputs[index-1])
            self.assertNotIn(self.case["note"],fake.calls[index].messages[1]["content"])
            self.assertEqual(fake.calls[index].model_deployment,"openai/test-model")
            self.assertEqual(len(fake.calls[index].messages),2)
        self.assertNotIn("truth",json.dumps(envelope))

    def test_inner_failure_is_not_a_medication_error(self):
        module=load_client_with_stub_helm()
        fake=FakeAutoClient(expected_outputs(self.case),fail_at=2)
        result=module.MedicationHandoffLiveClient(auto_client=fake).make_request(
            Obj(prompt=json.dumps(self.envelope)))
        self.assertFalse(result.success)
        payload=json.loads(result.completions[0].text)
        self.assertFalse(payload["execution_complete"])
        self.assertEqual(payload["completed_stages"],2)
        self.assertEqual(len(fake.calls),3)
        self.assertEqual(len(payload["partial_outputs"]),2)

    def test_local_adapter_registration_is_idempotent_and_reversible(self):
        needle='        else:\n            raise ValueError(f"Invalid adaptation method: {method}")'
        with tempfile.TemporaryDirectory() as directory:
            file=Path(directory)/"adapter_factory.py"
            file.write_text("def adapter(method,tokenizer_service,adapter_spec):\n        if method == \"noop\":\n            pass\n"+needle+"\n")
            self.assertTrue(install(file))
            updated=file.read_text()
            compile(updated,str(file),"exec")
            self.assertIn("MEDICATION_HANDOFF_ADAPTER_REGISTRATION",updated)
            self.assertFalse(install(file))
            self.assertEqual(updated,file.read_text())
            file.write_text("different version")
            with self.assertRaises(RuntimeError):
                install(file)

if __name__=="__main__":
    unittest.main()
