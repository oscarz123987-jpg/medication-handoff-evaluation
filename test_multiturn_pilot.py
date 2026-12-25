"""Offline tests: generated arithmetic, no source leakage and propagation scoring."""
import json
import unittest

from multiturn_pilot import cases, fields_at, input_expected, messages_for, run_case, score_trace, summarize


class TestMultiTurnPilot(unittest.TestCase):
    def setUp(self):
        self.case = cases(1, 42)[0]

    def valid_outputs(self):
        truth = self.case["truth"]
        return [json.dumps({key: truth[key] for key in fields_at(stage)}) for stage in range(1, 7)]

    def test_ground_truth_arithmetic(self):
        self.assertEqual(len(cases(40)), 40)
        self.assertEqual(cases(5, 42), cases(5, 42))
        for case in cases(40):
            t = case["truth"]
            self.assertEqual(float(t["dose_mg"]), 1000 * float(t["dose_g"]))
            self.assertEqual(float(t["mg_per_week"]), 7 * float(t["mg_per_day"]))
            self.assertEqual(float(t["ml_per_week"]), 7 * float(t["ml_per_day"]))
            self.assertNotIn("dose_mg", case["note"])

    def test_perfect_trace(self):
        result = score_trace(self.case, self.valid_outputs())
        self.assertTrue(result["final_pass"])
        self.assertFalse(result["any_intermediate_failure"])
        self.assertFalse(result["intermediate_failure_hidden_by_final"])
        self.assertFalse(result["any_recovery"])

    def test_recovered_intermediate_error(self):
        outputs = self.valid_outputs()
        bad = json.loads(outputs[1])
        bad["dose_mg"] = "999"
        outputs[1] = json.dumps(bad)
        scored = score_trace(self.case, outputs)
        self.assertTrue(scored["final_pass"])
        self.assertTrue(scored["intermediate_failure_hidden_by_final"])
        self.assertIn("dose_mg", scored["stages"][1]["new_errors"])
        self.assertIn("dose_mg", scored["stages"][2]["recovered_fields"])
        self.assertFalse(scored["stages"][2]["preserved_previous_input"])
        self.assertFalse(scored["stages"][2]["new_calculation_correct_given_input"])

    def test_propagated_error_and_conditional_correctness(self):
        outputs = self.valid_outputs()
        for i in range(1, 6):
            row = json.loads(outputs[i])
            row["dose_mg"] = "999"
            outputs[i] = json.dumps(row)
        scored = score_trace(self.case, outputs)
        self.assertFalse(scored["final_pass"])
        self.assertIn("dose_mg", scored["stages"][1]["new_errors"])
        self.assertIn("dose_mg", scored["stages"][2]["inherited_errors"])

    def test_unparseable_stage_and_zero_denominator(self):
        outputs = self.valid_outputs()
        outputs[0] = "not json"
        scored = score_trace(self.case, outputs)
        self.assertIn("drug", scored["stages"][0]["incorrect_fields"])
        self.assertIsNone(scored["stages"][1]["new_calculation_correct_given_input"])
        report = summarize([{"model": "stub", "score": scored}])
        self.assertEqual(report["stub"]["completed"], 1)
        self.assertIsNotNone(report["stub"]["final_pass_intermediate_failure_rate"])
        failed = score_trace(self.case, ["not json"] * 6)
        report = summarize([{"model": "stub", "score": failed}])
        self.assertIsNone(report["stub"]["final_pass_intermediate_failure_rate"])

    def test_no_earlier_context_leaks_into_downstream_calls(self):
        seen = []
        correct = self.valid_outputs()
        count = 0

        def call(model, messages):
            nonlocal count
            seen.append(messages)
            answer = correct[count]
            count += 1
            return answer

        outcome = run_case(self.case, "stub", call)
        self.assertEqual(count, 6)
        self.assertTrue(outcome["score"]["final_pass"])
        self.assertIn(self.case["note"], seen[0][1]["content"])
        for i in range(1, 6):
            self.assertEqual(seen[i][1]["content"], "Previous handoff record:\n" + correct[i - 1])
            self.assertNotIn(self.case["note"], seen[i][1]["content"])
            self.assertEqual(len(seen[i]), 2)
            self.assertNotIn(self.case["truth"]["drug"], seen[i][0]["content"])

    def test_conditional_calculations_use_received_input(self):
        original = json.loads(self.valid_outputs()[1])
        original["dose_mg"] = "1000"
        expected = input_expected(original, 3)
        self.assertEqual(expected["ml_per_dose"], str(1000 / float(self.case["source"]["concentration_mg_per_ml"])).rstrip("0").rstrip(".") if "." in str(1000 / float(self.case["source"]["concentration_mg_per_ml"])) else str(int(1000 / float(self.case["source"]["concentration_mg_per_ml"]))))


if __name__ == "__main__":
    unittest.main()
