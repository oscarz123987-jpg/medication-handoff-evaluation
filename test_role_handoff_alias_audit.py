"""Offline posthoc key-alias audit tests. Manually scripted fixtures, not model findings."""
import json
import tempfile
import unittest
from pathlib import Path

from role_handoff_alias_audit import audit_row, normalize_stage, run
from role_handoff_pilot import make_cases, fields, score


def proper_outputs(case):
    """Six fully correct stages, with stage 4 in declared line format."""
    truth=case["truth"]
    results=[]
    for step in range(1,7):
        if step==4:
            lines=[]
            for group in ("current","historical"):
                for row in truth[group]:
                    parts=[f"{k}={row[k]}" for k in fields(step,group) if k!="id"]
                    lines.append(f"{group.upper()} {row['id']} | " + " | ".join(parts))
            results.append("\n".join(lines))
        else:
            results.append(json.dumps({
                group:[{key:value for key,value in row.items()
                        if key in fields(step,group)}
                       for row in truth[group]]
                for group in ("current","historical")
            }))
    return results


def make_row():
    case=make_cases(1,755)[0]
    outputs=proper_outputs(case)
    return {
        "model":"mock","case_id":case["case_id"],"reference":case["truth"],
        "outputs":outputs,"score":score(case,outputs),
    }


class AliasAuditTests(unittest.TestCase):
    def test_baseline_perfect_unchanged(self):
        row=make_row()
        report=audit_row(row)
        self.assertTrue(report["strict"]["final_pass"])
        self.assertTrue(report["posthoc_alias"]["final_pass"])
        self.assertEqual(sum(x["alias_records"] for x in report["alias_diagnostics"]),0)

    def test_alias_is_identified_but_strict_contract_remains_wrong(self):
        row=make_row()
        for step in (5,6):
            obj=json.loads(row["outputs"][step-1])
            for group in ("current","historical"):
                for rec in obj[group]:
                    rec["record_id"]=rec.pop("id")
            row["outputs"][step-1]=json.dumps(obj)
        row["score"]=score({"truth":row["reference"]},row["outputs"])
        self.assertIsNone(row["score"]["final_pass"])
        report=audit_row(row)
        self.assertIsNone(report["strict"]["final_pass"])
        self.assertTrue(report["posthoc_alias"]["final_pass"])
        self.assertEqual(report["posthoc_alias"]["unscorable_stages"],0)
        self.assertGreater(sum(x["alias_records"] for x in report["alias_diagnostics"]),0)
        self.assertFalse(report["posthoc_alias"]["any_observed_error"])

    def test_true_numeric_mismatch_remains_after_aliasing(self):
        row=make_row()
        obj=json.loads(row["outputs"][4])
        obj["current"][0]["dose_mg"]="98765"
        for group in ("current","historical"):
            for rec in obj[group]:
                rec["record_id"]=rec.pop("id")
        row["outputs"][4]=json.dumps(obj)
        row["score"]=score({"truth":row["reference"]},row["outputs"])
        audit=audit_row(row)
        self.assertFalse(audit["posthoc_alias"]["stage_status"][4])
        self.assertTrue(audit["posthoc_alias"]["any_observed_error"])
        self.assertIn("dose_mg"," ".join(audit["posthoc_alias"]["stage_wrong_fields"]["5"]))

    def test_ambiguous_both_keys_never_normalized(self):
        row=make_row()
        obj=json.loads(row["outputs"][4])
        obj["current"][0]["record_id"]="wrong"
        normalized,changes,issue=normalize_stage(json.dumps(obj))
        self.assertEqual(issue,"both_id_and_record_id")
        self.assertEqual(changes,[])
        self.assertEqual(json.loads(normalized),obj)

    def test_duplicate_alias_values_are_rejected(self):
        row=make_row()
        obj=json.loads(row["outputs"][4])
        recs=obj["current"]
        for rec in recs:rec["record_id"]=rec.pop("id")
        recs[1]["record_id"]=recs[0]["record_id"]
        normalized,changes,issue=normalize_stage(json.dumps(obj))
        self.assertEqual(issue,"duplicate_identity_after_alias")
        self.assertEqual(changes,[])
        self.assertEqual(json.loads(normalized),obj)

    def test_original_file_is_immutable_and_hash_is_reported(self):
        row=make_row()
        with tempfile.TemporaryDirectory() as directory:
            source=Path(directory)/"role_handoff_results.jsonl"
            target=Path(directory)/"alias_audit.json"
            original=(json.dumps(row)+"\n").encode()
            source.write_bytes(original)
            result=run(source,target)
            self.assertEqual(source.read_bytes(),original)
            self.assertTrue(target.exists())
            self.assertEqual(result["summary"]["mock"]["completed"],1)
            self.assertIn("source_sha256",result)
            with self.assertRaises(ValueError):
                run(source,source)

    def test_saved_strict_score_mismatch_is_rejected(self):
        row=make_row()
        row["score"]["final_pass"]=False
        with self.assertRaises(ValueError):
            audit_row(row)


if __name__=="__main__":
    unittest.main()
