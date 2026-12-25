"""Scenario: only synthetic note is put into model-facing envelope; truth stays in metadata."""
from __future__ import annotations
import json
from helm.benchmark.scenarios.scenario import Scenario, Instance, Input, TEST_SPLIT
from role_handoff_pilot import make_cases
from .protocol import PROTOCOL

class MedicationHandoffLiveScenario(Scenario):
    name = "medication_handoff_live"
    description = "Six-call synthetic current/historical medication information transfer; no care advice"
    tags = ["medical", "synthetic", "development", "information-handoff"]
    def __init__(self, n_cases: int = 40, seed: int = 20261225):
        super().__init__()
        self.n_cases = int(n_cases)
        self.seed = int(seed)
    def get_instances(self, output_path):
        del output_path
        result=[]
        for item in make_cases(self.n_cases, self.seed):
            envelope={"handoff_protocol":PROTOCOL,"case_id":item["case_id"],"note":item["note"]}
            result.append(Instance(
                input=Input(text=json.dumps(envelope,sort_keys=True)),
                references=[],split=TEST_SPLIT,id=item["case_id"],
                extra_data={"truth":item["truth"],"source":item["source"],
                            "protocol":PROTOCOL}
            ))
        return result
