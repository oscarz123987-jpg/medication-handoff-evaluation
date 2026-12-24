"""Pure offline stress benchmark validation; never invokes a model API."""
import json
import unittest
from decimal import Decimal

from stress_pilot import (
    make_cases, fields_for, expected_record, expected_from_received,
    prompt, run_case, score, summary, unpack,
)


def correct_outputs(case):
    reference = case["truth"]
    original_ids = [m["id"] for m in case["source"]]
    result = []
    for stage in range(1, 11):
        ids = sorted(original_ids) if stage >= 8 else original_ids
        med = [{field: reference[mid][field] for field in fields_for(stage)} for mid in ids]
        output = {"medications": med}
        if stage >= 9:
            output["medication_count"] = len(ids)
        result.append(json.dumps(output))
    return result


class StressPilotTests(unittest.TestCase):
    def setUp(self):
        self.case = make_cases(1, 12)[0]

    def test_case_generation_and_reference(self):
        a = make_cases(40)
        self.assertEqual(a, make_cases(40))
        self.assertEqual(len(a), 40)
        for case in a:
            self.assertTrue(3 <= len(case["source"]) <= 5)
            self.assertEqual(len({m["id"] for m in case["source"]}), len(case["source"]))
            self.assertEqual(set(m["dose_unit"] for m in case["source"]) <= {"g", "mg", "mcg"}, True)
            for raw in case["source"]:
                truth = expected_record(raw)
                self.assertEqual(truth, case["truth"][raw["id"]])
                self.assertEqual(Decimal(truth["mg_per_week"]), 7 * Decimal(truth["mg_per_day"]))
                self.assertEqual(Decimal(truth["ml_per_week"]), 7 * Decimal(truth["ml_per_day"]))

    def test_perfect_run(self):
        scored = score(self.case, correct_outputs(self.case))
        self.assertTrue(scored["final_pass"])
        self.assertFalse(scored["any_intermediate_failure"])
        self.assertFalse(scored["any_recovery"])
        self.assertFalse(scored["intermediate_failure_hidden_by_final"])
        self.assertTrue(all(s["stage_correct_against_source"] for s in scored["stages"]))
        self.assertEqual(summary([{"model": "stub", "score": scored}])["stub"]["stage_errors"]["8"], 0)

    def test_swapped_values_are_not_accepted(self):
        outputs = correct_outputs(self.case)
        row = json.loads(outputs[2])
        row["medications"][0]["drug"], row["medications"][1]["drug"] = row["medications"][1]["drug"], row["medications"][0]["drug"]
        # Even when names coincide by chance, a changed amount must be caught.
        row["medications"][0]["dose_mg"] = "99999"
        outputs[2] = json.dumps(row)
        scored = score(self.case, outputs)
        self.assertFalse(scored["stages"][2]["stage_correct_against_source"])
        self.assertTrue(scored["final_pass"])
        self.assertTrue(scored["intermediate_failure_hidden_by_final"])
        self.assertTrue(scored["any_recovery"])

    def test_duplicate_and_missing_id(self):
        outputs = correct_outputs(self.case)
        row = json.loads(outputs[0])
        row["medications"][1]["id"] = row["medications"][0]["id"]
        outputs[0] = json.dumps(row)
        scored = score(self.case, outputs)
        self.assertFalse(scored["stages"][0]["medication_ids_valid"])
        self.assertFalse(scored["stages"][0]["stage_correct_against_source"])
        self.assertTrue(scored["final_pass"])

    def test_sorting_stage_is_checked(self):
        outputs = correct_outputs(self.case)
        row = json.loads(outputs[7])
        row["medications"].reverse()
        outputs[7] = json.dumps(row)
        scored = score(self.case, outputs)
        self.assertFalse(scored["stages"][7]["stage_correct_against_source"])
        self.assertTrue(scored["final_pass"])

    def test_conditional_correctness_and_inheritance(self):
        outputs = correct_outputs(self.case)
        row2 = json.loads(outputs[1])
        row2["medications"][0]["dose_mg"] = "999"
        outputs[1] = json.dumps(row2)
        row3 = json.loads(outputs[2])
        row3["medications"][0]["dose_mg"] = "999"
        outputs[2] = json.dumps(row3)
        scored = score(self.case, outputs)
        first_id = self.case["source"][0]["id"]
        self.assertIn(first_id + ".dose_mg", scored["stages"][1]["new_errors"])
        self.assertIn(first_id + ".dose_mg", scored["stages"][2]["inherited_errors"])
        self.assertIn(first_id + ".dose_mg", scored["stages"][3]["recovered_fields"])
        self.assertFalse(scored["stages"][2]["new_work_correct_given_input"])

    def test_no_leak_and_exact_ten_calls(self):
        answers = correct_outputs(self.case)
        observed = []
        def caller(model, msgs):
            observed.append(msgs)
            return answers[len(observed) - 1]
        result = run_case(self.case, "stub", caller)
        self.assertEqual(len(observed), 10)
        self.assertTrue(result["score"]["final_pass"])
        self.assertIn(self.case["note"], observed[0][1]["content"])
        for index in range(1, 10):
            self.assertEqual(observed[index][1]["content"], "Most recent handoff:\n" + answers[index - 1])
            self.assertNotIn(self.case["note"], observed[index][1]["content"])
            self.assertEqual(len(observed[index]), 2)

    def test_invalid_json_does_not_crash(self):
        outputs = correct_outputs(self.case)
        outputs[3] = "not json"
        out = score(self.case, outputs)
        self.assertFalse(out["stages"][3]["valid_json"])
        self.assertIsNone(out["stages"][4]["new_work_correct_given_input"])
        errors = score(self.case, ["not json"] * 10)
        self.assertFalse(errors["final_pass"])
        self.assertIsNone(summary([{"model": "stub", "score": errors}])["stub"]["hidden_intermediate_error_rate"])

    def test_medication_count_checked(self):
        outputs = correct_outputs(self.case)
        count = json.loads(outputs[8])
        count["medication_count"] = 1
        outputs[8] = json.dumps(count)
        s = score(self.case, outputs)
        self.assertFalse(s["stages"][8]["stage_correct_against_source"])
        self.assertTrue(s["final_pass"])


if __name__ == "__main__":
    unittest.main()
