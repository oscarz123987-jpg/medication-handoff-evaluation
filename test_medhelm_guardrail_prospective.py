"""Synthetic mock tests for prospective runner; zero model or Azure calls."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from medhelm_guardrail_prospective import (
    ARMS, MAX_CALLS, N_CASES, dataset, digest, plan, run_arm, run, summarize
)
from role_handoff_pilot import make_cases
from test_role_handoff_pilot import expected_outputs


class ProspectiveTests(unittest.TestCase):
    def setUp(self):
        self.case=make_cases(1,20261226)[0]
        self.outputs=expected_outputs(self.case)

    def test_locked_offline_plan(self):
        p=plan()
        self.assertEqual(p["cases"],50)
        self.assertEqual(p["nominal_model_calls"],600)
        self.assertEqual(p["maximum_model_calls"],MAX_CALLS)
        self.assertEqual(p["model"],"gpt-4o-mini")
        self.assertEqual(len(p["dataset_fingerprint"]),64)

    def test_guarded_six_stage_clean_fixture(self):
        counter=[0]
        def fake(*args):
            index=counter[0]
            counter[0]+=1
            return self.outputs[index]
        with tempfile.TemporaryDirectory() as folder:
            saved=Path(folder)/"checkpoint.jsonl"
            result=run_arm(self.case,"guarded",call=fake,api_key="unused",
                           base_url="fake://",timeout=1,event_file=saved,
                           cached={},experiment_id="fixture")
            self.assertEqual(result["model_calls"],6)
            self.assertTrue(result["primary_success"])
            self.assertEqual(result["status"],"factually_correct")
            self.assertEqual(len(result["accepted_outputs"]),6)
            self.assertEqual(counter[0],6)

    def test_missing_ids_are_restored_by_gate(self):
        mocked=list(self.outputs)
        obj=json.loads(mocked[4])
        for records in obj.values():
            for record in records:
                record.pop("id")
        mocked[4]=json.dumps(obj)
        counter=[0]
        def fake(*args):
            n=counter[0]
            counter[0]+=1
            return mocked[n]
        with tempfile.TemporaryDirectory() as folder:
            result=run_arm(self.case,"guarded",call=fake,api_key="none",
                           base_url="fake://",timeout=1,
                           event_file=Path(folder)/"calls.jsonl",cached={},
                           experiment_id="fixture")
        self.assertTrue(result["primary_success"])
        self.assertEqual(result["model_calls"],6)
        self.assertTrue(any(e.get("repair_method")=="unique_prior_fingerprint"
                            for e in result["guard_events"]))

    def test_unsupported_facts_abort_after_retry(self):
        outputs=list(self.outputs)
        invalid=json.loads(outputs[4])
        invalid["current"][0].pop("id")
        invalid["current"][0]["drug"]="UNMATCHED"
        outputs[4]=json.dumps(invalid)
        outputs.insert(5,json.dumps(invalid))
        counter=[0]
        def fake(*args):
            n=counter[0]
            counter[0]+=1
            return outputs[n]
        with tempfile.TemporaryDirectory() as folder:
            result=run_arm(self.case,"guarded",call=fake,api_key="none",
                           base_url="fake://",timeout=1,
                           event_file=Path(folder)/"calls.jsonl",cached={},
                           experiment_id="fixture")
        self.assertEqual(result["status"],"aborted")
        self.assertEqual(result["abort_stage"],5)
        self.assertEqual(result["model_calls"],6)
        self.assertFalse(result["primary_success"])

    def test_resume_keeps_model_inputs_identical(self):
        def fresh_counter():
            count=[0]
            def fake(*args):
                value=self.outputs[count[0]]
                count[0]+=1
                return value
            return fake,count
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"calls.jsonl"
            saved={}
            fake,count=fresh_counter()
            first=run_arm(self.case,"guarded",call=fake,api_key="none",
                          base_url="fake://",timeout=1,event_file=path,
                          cached=saved,experiment_id="fixture")
            self.assertEqual(count[0],6)
            fake2,count2=fresh_counter()
            second=run_arm(self.case,"guarded",call=fake2,api_key="none",
                           base_url="fake://",timeout=1,event_file=path,
                           cached=saved,experiment_id="fixture")
            self.assertEqual(count2[0],0)
            self.assertEqual(first["status"],second["status"])

    def test_full_50_case_mocked_study_and_resume(self):
        cases=dataset()
        calls=[0]
        def fake(*args):
            n=calls[0]
            calls[0]+=1
            case=cases[n//12]
            return expected_outputs(case)[n%6]
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)/"study.jsonl"
            checkpoint=Path(folder)/"events.jsonl"
            s=run(base_url="fake://api",api_key="unused",timeout=1,
                  out=out,checkpoint=checkpoint,call=fake)
            self.assertEqual(calls[0],600)
            self.assertEqual(s["arms"]["guarded"]["correct_and_scorable"],50)
            self.assertEqual(s["arms"]["final_only"]["correct_and_scorable"],50)
            self.assertEqual(s["arms"]["guarded"]["model_calls"],300)
            self.assertEqual(s["arms"]["final_only"]["model_calls"],300)
            self.assertEqual(out.read_text().count("\n"),50)
            def fail(*_):
                raise AssertionError("Already checkpointed model inference repeated")
            resume=run(base_url="fake://api",api_key="unused",timeout=1,
                       out=out,checkpoint=checkpoint,call=fail)
            self.assertEqual(resume["experiment_id"],s["experiment_id"])

    def test_all_aborts_fail_primary(self):
        rows=[{"arms":{
            "guarded":{"status":"aborted","model_calls":2,"accepted_outputs":["only one"],
                       "attempts":[{"attempt":1,"accepted":True},
                                   {"attempt":1,"accepted":False}],
                       "guard_events":[],"primary_success":False},
            "final_only":{"status":"factually_correct","model_calls":6,
                          "accepted_outputs":["x"]*6,
                          "attempts":[{"attempt":1,"accepted":True}]*6,
                          "guard_events":[],"primary_success":True}
        }} for _ in range(N_CASES)]
        s=summarize(rows)
        self.assertEqual(s["arms"]["guarded"]["correct_and_scorable"],0)
        self.assertEqual(s["arms"]["guarded"]["aborted"],50)
        self.assertEqual(s["final_only_only"],50)


if __name__=="__main__":
    unittest.main()
