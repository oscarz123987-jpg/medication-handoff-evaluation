"""No API calls: guardrail correctness, rejection safety and honest replay tests."""
import copy
import json
import unittest

from medhelm_handoff_guardrail import (
    GuardrailRejection,HandoffGuardrail,check_stage,replay_diagnostics
)
from role_handoff_pilot import make_cases
from test_role_handoff_pilot import expected_outputs


class GuardrailTests(unittest.TestCase):
    def setUp(self):
        self.case=make_cases(1,20261225)[0]
        self.raw=expected_outputs(self.case)

    def test_clean_all_six_stages(self):
        g=HandoffGuardrail()
        for i,text in enumerate(self.raw,1):
            emitted=g.accept(i,text)
            self.assertIsInstance(emitted,str)
        self.assertEqual(g.stage,6)
        self.assertEqual(g.events,[])

    def test_stage2_wrong_volume_repaired_before_handoff(self):
        g=HandoffGuardrail()
        g.accept(1,self.raw[0])
        obj=json.loads(self.raw[1])
        original=obj["current"][0]["ml_per_dose"]
        obj["current"][0]["ml_per_dose"]="999999"
        corrected=g.accept(2,json.dumps(obj))
        self.assertEqual(json.loads(corrected)["current"][0]["ml_per_dose"],original)
        self.assertEqual(g.events[0]["field"],"ml_per_dose")
        self.assertEqual(g.events[0]["stage"],2)

    def test_stage2_wrong_dose_mg_also_fixed_from_prior_input(self):
        g=HandoffGuardrail()
        g.accept(1,self.raw[0])
        obj=json.loads(self.raw[1])
        original=obj["current"][0]["dose_mg"]
        obj["current"][0]["dose_mg"]="999"
        out=g.accept(2,json.dumps(obj))
        self.assertEqual(json.loads(out)["current"][0]["dose_mg"],original)

    def test_source_dose_loss_rejected_not_guessed(self):
        g=HandoffGuardrail()
        g.accept(1,self.raw[0])
        obj=json.loads(self.raw[1])
        obj["current"][0]["dose_value"]="991"
        before=g.last
        with self.assertRaises(GuardrailRejection):
            g.accept(2,json.dumps(obj))
        self.assertIs(g.last,before)
        self.assertEqual(g.stage,1)
        self.assertEqual(g.events[-1]["event"],"rejected")

    def test_identity_loss_rejected_not_recovered_from_reference(self):
        g=HandoffGuardrail()
        g.accept(1,self.raw[0])
        obj=json.loads(self.raw[1])
        obj["current"][0].pop("id")
        with self.assertRaises(GuardrailRejection):
            g.accept(2,json.dumps(obj))
        self.assertEqual(g.stage,1)

    def test_stage4_text_input_compared_with_previous_fields(self):
        g=HandoffGuardrail()
        for i in range(1,4):
            g.accept(i,self.raw[i-1])
        corrupted=self.raw[3].replace("ml_per_dose=", "ml_per_dose=9999",1)
        with self.assertRaises(GuardrailRejection):
            g.accept(4,corrupted)
        self.assertEqual(g.stage,3)
        g.accept(4,self.raw[3])
        self.assertEqual(g.stage,4)

    def test_stage5_alias_normalization_requires_same_identities(self):
        g=HandoffGuardrail()
        for i in range(1,5):
            g.accept(i,self.raw[i-1])
        obj=json.loads(self.raw[4])
        for rows in obj.values():
            for rec in rows:
                rec["record_id"]=rec.pop("id")
        g.accept(5,json.dumps(obj))
        self.assertIn('"id"',g.last["accepted_text"])
        self.assertEqual(g.stage,5)

    def test_stage5_missing_identity_recovers_only_from_previous_accepted_output(self):
        g=HandoffGuardrail()
        for i in range(1,5):
            g.accept(i,self.raw[i-1])
        obj=json.loads(self.raw[4])
        recovered_id=obj["current"][0].pop("id")
        text=g.accept(5,json.dumps(obj))
        self.assertEqual(json.loads(text)["current"][0]["id"],recovered_id)
        self.assertTrue(any(e.get("repair_method")=="unique_prior_fingerprint" for e in g.events))
        self.assertEqual(g.stage,5)

    def test_stage5_ambiguous_or_changed_fingerprint_rejected(self):
        g=HandoffGuardrail()
        for i in range(1,5):
            g.accept(i,self.raw[i-1])
        obj=json.loads(self.raw[4])
        obj["current"][0].pop("id")
        obj["current"][0]["drug"]="INVENTED-DRUG"
        with self.assertRaises(GuardrailRejection):
            g.accept(5,json.dumps(obj))
        self.assertEqual(g.stage,4)

    def test_replay_refuses_counterfactual_claim(self):
        row={"case_id":self.case["case_id"],"outputs":list(self.raw)}
        obj=json.loads(row["outputs"][1])
        obj["current"][0]["ml_per_dose"]="99999"
        row["outputs"][1]=json.dumps(obj)
        result=replay_diagnostics(row)
        self.assertEqual(result["status"],"first_intervention_requires_fresh_downstream_calls")
        self.assertEqual(result["at_stage"],2)
        self.assertNotIn("final_correct",result)

    def test_replay_unmodified_clean_trace(self):
        row={"case_id":self.case["case_id"],"outputs":list(self.raw)}
        result=replay_diagnostics(row)
        self.assertEqual(result["status"],"fully_accepted_original_trace")

    def test_invalid_order_fails(self):
        gate=HandoffGuardrail()
        with self.assertRaises(GuardrailRejection):
            gate.accept(2,self.raw[1])

if __name__=="__main__":
    unittest.main()
