"""No network, no model judge. Validate lineage and HAIME-style contract."""
import json
import unittest

from haime_trace_addon.lineage import score_trace, summarize, TraceValidationError
from haime_trace_addon.adapter import evaluate_job, stress_row_to_job_instance
from stress_pilot import make_cases, fields_for, STAGE_NAMES


def ref():
    return [
        {"id":"RX01","drug":"Fictional-A","dose_mg":"500","ml":"10"},
        {"id":"RX02","drug":"Fictional-B","dose_mg":"250","ml":"5"}
    ]


def traces():
    return [
        {"stage_id":"extract","records":[dict(r) for r in ref()]},
        {"stage_id":"convert","records":[dict(r) for r in ref()]},
        {"stage_id":"final","records":[dict(r) for r in ref()]},
    ]


class LineageTests(unittest.TestCase):
    def test_perfect(self):
        x=score_trace(ref(),traces(),numeric_fields=["dose_mg","ml"])
        self.assertTrue(x["metrics"]["final_exact_match"])
        self.assertEqual(x["metrics"]["stage_accuracy"],1.0)
        self.assertEqual(x["metrics"]["first_observed_error_count"],0)
        self.assertFalse(x["metrics"]["final_pass_intermediate_failure"])

    def test_introduced_recovered_and_hidden(self):
        t=traces()
        t[1]["records"][0]["dose_mg"]="999"
        x=score_trace(ref(),t,numeric_fields=["dose_mg","ml"])
        self.assertTrue(x["metrics"]["final_exact_match"])
        self.assertTrue(x["metrics"]["final_pass_intermediate_failure"])
        self.assertEqual(x["metrics"]["first_observed_error_count"],1)
        self.assertEqual(x["metrics"]["correction_event_count"],1)
        self.assertEqual(x["resolved_episodes"][0]["first_observed_wrong_stage"],"convert")
        self.assertEqual(x["resolved_episodes"][0]["corrected_at"],"final")

    def test_inherited_then_corrected(self):
        t=traces()
        t[0]["records"][0]["drug"]="Incorrect"
        t[1]["records"][0]["drug"]="Incorrect"
        x=score_trace(ref(),t)
        self.assertEqual(x["metrics"]["first_observed_error_count"],1)
        self.assertEqual(x["metrics"]["persisting_discrepancy_count"],1)
        self.assertEqual(x["metrics"]["correction_event_count"],1)
        self.assertEqual(x["resolved_episodes"][0]["first_observed_wrong_stage"],"extract")

    def test_same_final_and_stage_pass_but_different_lineage(self):
        a=traces()
        b=traces()
        a[1]["records"][0]["dose_mg"]="999"
        b[1]["records"][0]["dose_mg"]="999"
        b[1]["records"][1]["drug"]="Wrong"
        ea=score_trace(ref(),a,numeric_fields=["dose_mg","ml"])
        eb=score_trace(ref(),b,numeric_fields=["dose_mg","ml"])
        self.assertEqual([s["correct_against_reference"] for s in ea["stages"]],
                         [s["correct_against_reference"] for s in eb["stages"]])
        self.assertEqual(ea["metrics"]["final_exact_match"],eb["metrics"]["final_exact_match"])
        self.assertNotEqual(ea["metrics"]["first_observed_error_count"],
                            eb["metrics"]["first_observed_error_count"])

    def test_missing_records_and_duplicate_ids_do_not_fake_field_attribution(self):
        t=traces()
        t[1]["records"][1]["id"]="RX01"
        x=score_trace(ref(),t)
        self.assertIsNone(x["stages"][1]["correct_against_reference"])
        self.assertEqual(x["metrics"]["invalid_stage_count"],1)
        self.assertIsNone(x["metrics"]["final_pass_intermediate_failure"])
        self.assertEqual(x["metrics"]["first_observed_error_count"],0)

    def test_numeric_strings_normalized_with_explicit_schema(self):
        t=traces()
        t[1]["records"][0]["dose_mg"]=500
        x=score_trace(ref(),t,numeric_fields=["dose_mg","ml"])
        self.assertTrue(x["stages"][1]["correct_against_reference"])
        y=score_trace(ref(),t)
        self.assertFalse(y["stages"][1]["correct_against_reference"])

    def test_fields_appear_later_and_missing_field_is_error(self):
        reference=[{"id":"R","drug":"X","mg":"5"}]
        steps=[
            {"stage_id":"extract","records":[{"id":"R","drug":"X"}]},
            {"stage_id":"convert","records":[{"id":"R","drug":"X"}]},
        ]
        x=score_trace(reference,steps,fields_by_stage=[["drug"],["drug","mg"]],numeric_fields=["mg"])
        self.assertTrue(x["stages"][0]["correct_against_reference"])
        self.assertFalse(x["stages"][1]["correct_against_reference"])
        self.assertEqual(x["metrics"]["first_observed_error_count"],1)

    def test_invalid_schema_rejected(self):
        with self.assertRaises(TraceValidationError):
            score_trace(ref(),traces(),fields_by_stage=[["drug"],["drug"],["drug"]])
        with self.assertRaises(TraceValidationError):
            score_trace(ref(),traces(),numeric_fields=["unknown"])

    def test_haime_job_envelope(self):
        reference={"records":ref(),"numeric_fields":["dose_mg","ml"]}
        data={"model_run":{"dataset":{"instances":[
            {"id":"case-1","references":[{"output":reference}]}
        ]},"results":[{"completions":{"text":json.dumps({"stages":traces()})}}]}}
        output=evaluate_job(data)
        self.assertEqual(output["successful_evaluations"],1)
        self.assertEqual(output["invalid_evaluations"],0)
        self.assertTrue(output["results"][0]["metrics"]["final_exact_match"])
        data["model_run"]["results"].append(data["model_run"]["results"][0])
        with self.assertRaises(TraceValidationError):
            evaluate_job(data)

    def test_stress_row_adapter(self):
        case=make_cases(1,333)[0]
        outputs=[]
        for step in range(1,11):
            ids=[p["id"] for p in case["source"]]
            if step>=8:
                ids.sort()
            records=[{k:v for k,v in case["truth"][mid].items() if k in fields_for(step)}
                     for mid in ids]
            row={"medications":records}
            if step>=9:
                row["medication_count"]=len(ids)
            outputs.append(json.dumps(row))
        extracted=stress_row_to_job_instance({"source":case["source"],"reference":case["truth"],
                                               "outputs":outputs,"case_id":case["case_id"]})
        report=evaluate_job({"model_run":{"dataset":{"instances":[extracted["instance"]]},
                                         "results":[extracted["result"]]}})
        self.assertEqual(report["successful_evaluations"],1)
        self.assertTrue(report["results"][0]["metrics"]["final_exact_match"])

if __name__=="__main__":
    unittest.main()
