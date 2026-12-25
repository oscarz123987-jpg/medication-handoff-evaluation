"""Test scripted fixture oracle, fair strong baseline, and evaluation readout."""
import unittest
from haime_trace_addon.comparison import compare, generate, independent_field_diff, REFERENCE
from haime_trace_addon.lineage import score_trace


class ComparativeValidation(unittest.TestCase):
    def test_all_scripted_cases_match_independent_oracle(self):
        report=compare()
        self.assertEqual(report["cases"],12)
        self.assertGreater(report["oracle_intro_events"],12)
        self.assertGreater(report["oracle_correction_events"],5)
        self.assertEqual(report["independent_full_field_diff_exact_case_matches"],12)
        self.assertEqual(report["lineage_exact_case_matches"],12)
        self.assertTrue(all(row["independent_fieldwise_exact_oracle"] and
                            row["lineage_exact_oracle"] for row in report["cases_detail"]))

    def test_final_correct_with_transient_error(self):
        row=next(x for x in compare()["cases_detail"] if x["case"]=="transient_dose")
        self.assertTrue(row["final_exact_match"])
        self.assertEqual(row["stage_pass_vector"],[True,False,True,True])
        self.assertEqual(len(row["oracle_introductions"]),1)
        self.assertEqual(len(row["oracle_corrections"]),1)

    def test_full_field_baseline_equally_informative(self):
        for example in generate():
            events,corrections=independent_field_diff(example["stages"])
            self.assertEqual(events,example["oracle_introductions"])
            self.assertEqual(corrections,example["oracle_corrections"])

    def test_recurrence_has_two_distinct_error_onsets(self):
        row=next(x for x in compare()["cases_detail"] if x["case"]=="recurring_dose")
        self.assertEqual(len(row["oracle_introductions"]),2)
        self.assertEqual(len(row["oracle_corrections"]),1)

    def test_distinct_field_histories_same_binary_stage_flags(self):
        a=next(x for x in compare()["cases_detail"] if x["case"]=="transient_dose")
        b=next(x for x in compare()["cases_detail"] if x["case"]=="two_fields_same_stage")
        self.assertEqual(a["stage_pass_vector"],b["stage_pass_vector"])
        self.assertEqual(a["final_exact_match"],b["final_exact_match"])
        self.assertNotEqual(a["oracle_introductions"],b["oracle_introductions"])

if __name__=="__main__":
    unittest.main()
