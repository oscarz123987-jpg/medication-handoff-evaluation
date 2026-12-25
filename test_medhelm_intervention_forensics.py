"""Offline synthetic fixtures to verify forensic analysis has no hidden inference."""
import copy
import hashlib
import json
import unittest

from handoff_detection_comparison import score_stage
from medhelm_intervention_comparison import prepare
from medhelm_intervention_forensics import examine
from role_handoff_pilot import make_cases
from test_role_handoff_pilot import expected_outputs


class ForensicsTests(unittest.TestCase):
    def setUp(self):
        self.original=[]
        self.trial=[]
        for case in make_cases(50,20261225):
            outputs=expected_outputs(case)
            original={"case_id":case["case_id"],"model":"gpt-4o-mini",
                      "source":case["source"],"reference":case["truth"],
                      "note":case["note"],"outputs":outputs}
            plan=prepare(original)
            self.original.append(original)
            arms={}
            for arm in ("early","final"):
                full=list(outputs)
                full[1]=plan[arm]
                check=score_stage({"source":original["source"],"outputs":full},6)
                arms[arm]={"outputs":full[2:],"final_check":check,"strict_final":True,
                           "final_patch":None}
            self.trial.append({
                "case_id":original["case_id"],
                "common_stage2_sha256":plan["common_stage2_sha256"],
                "arm_results":arms
            })

    def test_synthetic_complete_comparison(self):
        report=examine(self.original,self.trial)
        self.assertEqual(report["summary"]["both"],50)
        self.assertEqual(report["summary"]["neither"],0)
        self.assertEqual(report["summary"]["early_only"],[])
        self.assertEqual(report["summary"]["final_only"],[])

    def test_corrupt_final_is_reported_and_not_repaired_by_forensics(self):
        row=self.trial[2]["arm_results"]["early"]
        original=self.original[2]
        last=json.loads(row["outputs"][3])
        last["current"][0]["ml_per_dose"]="99999"
        row["outputs"][3]=json.dumps(last)
        outputs=list(original["outputs"])
        outputs[3:6]=row["outputs"][1:4]
        row["final_check"]=score_stage({"source":original["source"],"outputs":outputs},6)
        result=examine(self.original,self.trial)
        self.assertEqual(result["summary"]["final_only"],[self.original[2]["case_id"]])
        self.assertEqual(result["cases"][2]["arms"]["early"]["final_status"],"factually_wrong")

    def test_mismatched_prefix_refused(self):
        self.trial[0]["common_stage2_sha256"]="bad"
        with self.assertRaisesRegex(ValueError,"stage-2"):
            examine(self.original,self.trial)

if __name__=="__main__":
    unittest.main()
