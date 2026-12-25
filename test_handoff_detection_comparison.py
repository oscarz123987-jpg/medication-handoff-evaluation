"""No-network tests for early-vs-final comparison. All examples are authored fixtures."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from handoff_detection_comparison import (
    factual_errors, audit_row, run, summarize
)
from role_handoff_pilot import make_cases
from test_role_handoff_pilot import expected_outputs


class DetectionComparisonTests(unittest.TestCase):
    def setUp(self):
        case = make_cases(1, 20261225)[0]
        self.row = {
            "model": "fixture-model",
            "case_id": case["case_id"],
            "source": case["source"],
            "reference": case["truth"],
            "outputs": expected_outputs(case),
        }

    def test_clean_trace_has_no_warnings(self):
        result = audit_row(self.row)
        self.assertEqual(result["final_status"], "factually_correct")
        self.assertFalse(result["early_factual_errors_found"])
        summary = summarize([result])
        self.assertEqual(summary["final_any_failure_warnings"], 0)

    def test_physical_dose_equivalence_not_error(self):
        source = {
            "id": "H01", "drug": "SimMed-KA", "dose_value": "0.025",
            "dose_unit": "g", "concentration_mg_per_ml": "10",
            "route": "oral", "frequency_per_day": 2
        }
        observed = dict(source, dose_value=25, dose_unit="mg",
                        review_status="historical")
        self.assertEqual(factual_errors(observed, source, 6), [])

    def test_early_volume_error_persists_and_final_can_detect(self):
        row = copy.deepcopy(self.row)
        source_id = row["source"]["current"][0]["id"]
        for stage in (2, 3, 5, 6):
            obj = json.loads(row["outputs"][stage - 1])
            for rec in obj["current"]:
                if rec["id"] == source_id:
                    rec["ml_per_dose"] = 123456
            row["outputs"][stage - 1] = json.dumps(obj)
        # Modify the stage-4 text only in the relevant row.
        old = row["outputs"][3].splitlines()
        for n, line in enumerate(old):
            if line.startswith("CURRENT " + source_id + " "):
                import re
                old[n] = re.sub(r"ml_per_dose=[^| ]+", "ml_per_dose=123456", line)
        row["outputs"][3] = "\n".join(old)
        result = audit_row(row)
        self.assertEqual(result["first_early_factual_error_stage"], 2)
        self.assertEqual(result["early_detection_lead_stages"], 4)
        self.assertEqual(result["final_status"], "factually_wrong")
        self.assertTrue(any("ml_per_dose" in k for k in result["final_error_keys"]))

    def test_final_schema_failure_is_still_detected(self):
        row = copy.deepcopy(self.row)
        source_id = row["source"]["current"][0]["id"]
        for stage in (2, 3):
            obj = json.loads(row["outputs"][stage - 1])
            for rec in obj["current"]:
                if rec["id"] == source_id:
                    rec["ml_per_dose"] = 123456
            row["outputs"][stage - 1] = json.dumps(obj)
        # Later stages unchanged: the synthetic trace explicitly corrects the error.
        # Final malformed JSON should NOT be described as a missed final warning.
        row["outputs"][5] = "not valid JSON"
        result = audit_row(row)
        self.assertTrue(result["early_factual_errors_found"])
        self.assertTrue(result["final_schema_failure"])
        self.assertTrue(result["final_detects_failure"])
        self.assertFalse(result["final_detects_record_level_factual_error"])
        summary = summarize([result])
        self.assertEqual(summary["final_any_failure_warnings"], 1)
        self.assertEqual(
            summary["intermediate_factual_errors_where_final_is_schema_unscorable"], 1
        )

    def test_factual_wrong_final_without_prior_error_not_invented(self):
        row = copy.deepcopy(self.row)
        obj = json.loads(row["outputs"][5])
        obj["current"][0]["ml_per_dose"] = 999
        row["outputs"][5] = json.dumps(obj)
        result = audit_row(row)
        self.assertEqual(result["final_status"], "factually_wrong")
        self.assertFalse(result["early_factual_errors_found"])

    def test_raw_jsonl_never_mutated(self):
        with tempfile.TemporaryDirectory() as folder:
            input_file = Path(folder)/"input.jsonl"
            output_file = Path(folder)/"report.json"
            original = json.dumps(self.row)+"\n"
            input_file.write_text(original)
            result = run(input_file, output_file)
            self.assertEqual(original, input_file.read_text())
            self.assertEqual(result["counts"]["trajectories"], 1)
            with self.assertRaises(ValueError):
                run(input_file, input_file)


if __name__ == "__main__":
    unittest.main()
