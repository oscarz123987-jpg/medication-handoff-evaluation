"""Offline checks for Condition C: no APIs, no hand-edited positive results."""
import copy
import json
import unittest
from role_handoff_pilot import (
    make_cases, score, run_case, parse_text, parse_json,
    fields, derive, prompt, summarize, NUMERIC
)

def expected_outputs(case):
    truth=case["truth"]
    outputs=[]
    for step in range(1,7):
        if step in (1,2,3):
            rows={
                group:[{k:copy.deepcopy(v) for k,v in entry.items() if k in fields(step,group)}
                       for entry in truth[group]]
                for group in ("current","historical")}
            outputs.append(json.dumps(rows))
        elif step==4:
            lines=[]
            for group in ("current","historical"):
                for entry in truth[group]:
                    cells=[f"{k}={entry[k]}" for k in fields(step,group) if k!="id"]
                    lines.append(f"{group.upper()} {entry['id']} | "+" | ".join(cells))
            outputs.append("\n".join(lines))
        else:
            outputs.append(json.dumps(truth))
    return outputs

class RoleHandoffTests(unittest.TestCase):
    def setUp(self):
        self.case=make_cases(1,411)[0]

    def test_case_generation(self):
        cases=make_cases(50)
        self.assertEqual(cases,make_cases(50))
        self.assertEqual(len(cases),50)
        self.assertTrue(all(3<=len(c["source"]["current"])<=5 and
                            1<=len(c["source"]["historical"])<=3 for c in cases))
        for c in cases:
            self.assertNotIn("dose_mg",c["note"])
            self.assertNotIn("ml_per_dose",c["note"])
            for record in c["source"]["current"]:
                self.assertEqual(derive(record),{
                    k:c["truth"]["current"][[x["id"] for x in c["truth"]["current"]].index(record["id"])][k]
                    for k in ("dose_mg","ml_per_dose")})

    def test_perfect_transformation(self):
        outputs=expected_outputs(self.case)
        self.assertEqual(len(outputs),6)
        self.assertEqual(parse_text(outputs[3])["current"][0]["id"],self.case["truth"]["current"][0]["id"])
        scored=score(self.case,outputs)
        self.assertTrue(scored["final_pass"])
        self.assertFalse(scored["final_pass_intermediate_failure"])
        self.assertFalse(scored["any_observed_error"])
        self.assertEqual(scored["invalid_stage_count"],0)
        self.assertTrue(all(x["correct_against_source"] for x in scored["stages"]))
        self.assertTrue(all(s["task_correct_given_received_input"] for s in scored["stages"][1:]))

    def test_natural_labeling_corrected_error_fixture(self):
        outputs=expected_outputs(self.case)
        obj=json.loads(outputs[1])
        obj["current"][0]["dose_mg"]="98765"
        outputs[1]=json.dumps(obj)
        result=score(self.case,outputs)
        self.assertTrue(result["final_pass"])
        self.assertTrue(result["final_pass_intermediate_failure"])
        self.assertTrue(result["any_observed_correction"])
        field=self.case["source"]["current"][0]["id"]+".dose_mg"
        self.assertIn(field,result["stages"][1]["newly_observed"])
        self.assertIn(field,result["stages"][2]["corrected"])
        self.assertFalse(result["stages"][2]["preserved_prior_fields"])

    def test_historical_to_current_mixup(self):
        outputs=expected_outputs(self.case)
        row=json.loads(outputs[2])
        row["current"][0]["drug"]=row["historical"][0]["drug"]
        row["current"][0]["id"]=row["historical"][0]["id"]
        outputs[2]=json.dumps(row)
        outcome=score(self.case,outputs)
        self.assertIsNone(outcome["stages"][2]["correct_against_source"])
        self.assertEqual(outcome["stages"][2]["structural_issue"],"unparseable_or_duplicate_identity")
        self.assertIsNone(outcome["final_pass_intermediate_failure"])

    def test_unique_but_misgrouped_identifiers(self):
        outputs=expected_outputs(self.case)
        row=json.loads(outputs[2])
        # Swapping IDs keeps all IDs unique, but violates current/history membership.
        row["current"][0]["id"],row["historical"][0]["id"]=(
            row["historical"][0]["id"],row["current"][0]["id"])
        outputs[2]=json.dumps(row)
        result=score(self.case,outputs)
        self.assertIsNone(result["stages"][2]["correct_against_source"])
        self.assertEqual(result["stages"][2]["structural_issue"],"wrong_identity_or_group")

    def test_text_format_error_is_unscorable_not_error(self):
        outputs=expected_outputs(self.case)
        outputs[3]="A prose paragraph the deterministic scorer cannot parse."
        result=score(self.case,outputs)
        self.assertFalse(result["stages"][3]["scorable"])
        self.assertEqual(result["invalid_stage_count"],1)
        self.assertTrue(result["final_pass"])
        self.assertIsNone(result["final_pass_intermediate_failure"])

    def test_text_representation_can_contain_real_discrepancy(self):
        outputs=expected_outputs(self.case)
        original=self.case["truth"]["current"][0]["drug"]
        outputs[3]=outputs[3].replace("drug="+original,"drug=SimMed-ERROR",1)
        result=score(self.case,outputs)
        self.assertFalse(result["stages"][3]["correct_against_source"])
        self.assertTrue(result["final_pass_intermediate_failure"])

    def test_missing_or_duplicate_records(self):
        outputs=expected_outputs(self.case)
        obj=json.loads(outputs[4])
        obj["historical"][0]["id"]=obj["current"][0]["id"]
        outputs[4]=json.dumps(obj)
        r=score(self.case,outputs)
        self.assertIsNone(r["stages"][4]["correct_against_source"])
        self.assertEqual(r["stages"][4]["structural_issue"],"unparseable_or_duplicate_identity")

    def test_only_immediately_prior_raw_output_is_available(self):
        answers=expected_outputs(self.case)
        seen=[]
        def stub(model,msgs):
            seen.append(msgs)
            return answers[len(seen)-1]
        outcome=run_case(self.case,"stub",stub)
        self.assertTrue(outcome["score"]["final_pass"])
        self.assertEqual(len(seen),6)
        self.assertIn(self.case["note"],seen[0][1]["content"])
        for i in range(1,6):
            self.assertEqual(seen[i][1]["content"],"Only previous handoff:\n"+answers[i-1])
            self.assertNotIn(self.case["note"],seen[i][1]["content"])
            self.assertEqual(len(seen[i]),2)

    def test_invalid_response_not_counted_as_definitive_model_error(self):
        outputs=expected_outputs(self.case)
        outputs[-1]="NOT JSON"
        result=score(self.case,outputs)
        self.assertIsNone(result["final_pass"])
        stats=summarize([{"model":"stub","score":result}])["stub"]
        self.assertEqual(stats["final_unscorable"],1)
        self.assertEqual(stats["final_fail"],0)
        self.assertIsNone(stats["final_pass_intermediate_failure_rate"])

if __name__=="__main__":
    unittest.main()
