"""HAIME evaluator self-contained tests; no Microsoft tenant, model or Azure calls."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from trace_lineage.adapter import evaluate_job
from trace_lineage.lineage import score_trace, TraceValidationError


def make_job():
    path=Path(__file__).resolve().parents[1]/"sample_job.json"
    return json.loads(path.read_text())

class LineageTests(unittest.TestCase):
    def test_reference_and_final_match(self):
        report=evaluate_job(make_job())
        self.assertEqual(report["successful_evaluations"],1)
        self.assertEqual(report["invalid_evaluations"],0)
        self.assertTrue(report["results"][0]["metrics"]["final_exact_match"])
        self.assertEqual(report["results"][0]["metrics"]["invalid_stage_count"],0)

    def test_transient_factual_error_reports_onset_and_correction(self):
        job=make_job()
        trace=json.loads(job["model_run"]["results"][0]["completions"]["text"])
        trace["stages"][1]["records"][0]["dose_mg"]="5000"
        job["model_run"]["results"][0]["completions"]["text"]=json.dumps(trace)
        result=evaluate_job(job)["results"][0]
        self.assertEqual(result["metrics"]["first_observed_error_count"],1)
        self.assertEqual(result["metrics"]["correction_event_count"],1)
        self.assertTrue(result["metrics"]["final_pass_intermediate_failure"])

    def test_unscorable_duplicate_identity(self):
        job=make_job()
        trace=json.loads(job["model_run"]["results"][0]["completions"]["text"])
        trace["stages"][1]["records"].append(copy.deepcopy(trace["stages"][1]["records"][0]))
        job["model_run"]["results"][0]["completions"]["text"]=json.dumps(trace)
        result=evaluate_job(job)["results"][0]
        self.assertEqual(result["metrics"]["invalid_stage_count"],1)
        self.assertEqual(result["metrics"]["first_observed_error_count"],0)

    def test_no_silent_truncation(self):
        job=make_job()
        job["model_run"]["results"].append(copy.deepcopy(job["model_run"]["results"][0]))
        with self.assertRaises(TraceValidationError):
            evaluate_job(job)

    def test_invalid_completion_stays_invalid(self):
        job=make_job()
        job["model_run"]["results"][0]["completions"]["text"]="not json"
        result=evaluate_job(job)
        self.assertEqual(result["invalid_evaluations"],1)
        self.assertEqual(result["successful_evaluations"],0)

    def test_numeric_equivalent_and_categorical_different(self):
        job=make_job()
        trace=json.loads(job["model_run"]["results"][0]["completions"]["text"])
        trace["stages"][1]["records"][0]["dose_mg"]=5
        job["model_run"]["results"][0]["completions"]["text"]=json.dumps(trace)
        self.assertTrue(evaluate_job(job)["results"][0]["details"]["stages"][1]["correct_against_reference"])
        trace["stages"][1]["records"][0]["route"]="enteral"
        job["model_run"]["results"][0]["completions"]["text"]=json.dumps(trace)
        self.assertFalse(evaluate_job(job)["results"][0]["details"]["stages"][1]["correct_against_reference"])

    def test_does_not_change_input(self):
        job=make_job()
        original=json.dumps(job,sort_keys=True)
        evaluate_job(job)
        self.assertEqual(json.dumps(job,sort_keys=True),original)

    def test_azure_function_input_routing(self):
        from function_app import evaluate_trace_lineage
        class Blob:
            name="demo.json"
            def __init__(self,obj):self.payload=obj
            def read(self):return self.payload
        class Output:
            def __init__(self):self.writes=[]
            def set(self,text):self.writes.append(json.loads(text))
        other=make_job()
        other["metrics_type"]="summarization"
        out=Output()
        evaluate_trace_lineage(Blob(json.dumps(other).encode()),out)
        self.assertEqual(out.writes,[])
        evaluate_trace_lineage(Blob(json.dumps(make_job()).encode()),out)
        self.assertEqual(len(out.writes),1)
        self.assertEqual(out.writes[0]["metrics_type"],"trace_lineage")
        self.assertEqual(out.writes[0]["successful_evaluations"],1)
        evaluate_trace_lineage(Blob(json.dumps({"metrics_type":"trace_lineage"}).encode()),out)
        self.assertEqual(out.writes[-1]["status"],"invalid_job")

    def test_deployment_archive_contains_no_research_artifacts(self):
        from package import package, DEPLOY_FILES
        with tempfile.TemporaryDirectory() as tmp:
            out=package(Path(tmp)/"trace.zip")
            with ZipFile(out) as z:
                self.assertEqual(set(z.namelist()),set(DEPLOY_FILES))
                self.assertNotIn("sample_job.json",z.namelist())
                self.assertNotIn("local.settings.json.example",z.namelist())

if __name__=="__main__":
    unittest.main()
