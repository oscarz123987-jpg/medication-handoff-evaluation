"""Pure offline tests for post-hoc audit; authored inputs never presented as model evidence."""
import json, tempfile, unittest
from pathlib import Path
from role_handoff_pilot import make_cases,fields,score
from role_handoff_content_audit import normalize,audit_row,run
from test_role_handoff_pilot import expected_outputs

class ContentAuditTests(unittest.TestCase):
    def setUp(self):
        self.case=make_cases(1,20261225)[0]
        self.raw=expected_outputs(self.case)

    def row(self):
        return {"model":"fictional-test","case_id":self.case["case_id"],
                "reference":self.case["truth"],"outputs":list(self.raw),
                "score":score(self.case,self.raw)}

    def test_two_arrays_unambiguously_grouped(self):
        obj=json.loads(self.raw[4])
        changed=json.dumps(obj["current"])+"\n"+json.dumps(obj["historical"])
        parsed,events,err=normalize(changed)
        self.assertIsNone(err)
        self.assertIn("two_json_arrays",events)
        self.assertEqual(json.loads(parsed),obj)

    def test_aliases_are_allowed_not_forgiven_by_strict(self):
        row=self.row()
        for index in (4,5):
            original=json.loads(row["outputs"][index])
            alternative={
                "current_medications":[dict(x,record_id=x["id"]) for x in original["current"]],
                "historical_medications":[dict(x,record_id=x["id"]) for x in original["historical"]],
            }
            for group in ("current_medications","historical_medications"):
                for item in alternative[group]:item.pop("id")
            row["outputs"][index]=json.dumps(alternative)
        row["score"]=score({"truth":row["reference"]},row["outputs"])
        result=audit_row(row)
        self.assertIsNone(result["strict_final"])
        self.assertTrue(result["posthoc_final"])
        self.assertEqual(result["wrong_fields"],{})

    def test_real_content_error_not_normalized_away(self):
        row=self.row()
        altered=json.loads(row["outputs"][4])
        altered["current"][0]["dose_mg"]="918273"
        row["outputs"][4]=json.dumps(altered)
        row["score"]=score({"truth":row["reference"]},row["outputs"])
        result=audit_row(row)
        self.assertEqual(result["stage_status"][4],False)
        self.assertIn("dose_mg",str(result["wrong_fields"]))
        self.assertTrue(result["content_corrected"])

    def test_conflicting_identity_rejected(self):
        obj=json.loads(self.raw[4])
        obj["current"][0]["record_id"]="DIFFERENT"
        _,changes,err=normalize(json.dumps(obj))
        self.assertEqual(changes,[])
        self.assertEqual(err,"conflicting_identity_keys")

    def test_unlabeled_arrays_not_guessed(self):
        obj=json.loads(self.raw[4])
        for x in obj["current"]:x.pop("review_status")
        payload=json.dumps(obj["current"])+"\n"+json.dumps(obj["historical"])
        _,_,err=normalize(payload)
        self.assertEqual(err,"ambiguous_group")

    def test_file_immutability(self):
        row=self.row()
        with tempfile.TemporaryDirectory() as tmp:
            a=Path(tmp)/"original.jsonl";b=Path(tmp)/"audit.json"
            original=json.dumps(row)+"\n";a.write_text(original)
            result=run(a,b)
            self.assertEqual(a.read_text(),original)
            self.assertEqual(result["summary"]["fictional-test"]["posthoc_final_pass"],1)
            with self.assertRaises(ValueError):run(a,a)

if __name__=="__main__":
    unittest.main()
