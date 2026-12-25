"""Mocked API tests. These tests do not run models or generate research evidence."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from medhelm_intervention_comparison import (
    FROZEN_SHA256, prepare, safe_volume_patch, execute, summarize, validate_study
)
from role_handoff_pilot import make_cases
from test_role_handoff_pilot import expected_outputs


class InterventionTests(unittest.TestCase):
    def setUp(self):
        self.case = make_cases(1, 20261225)[0]
        self.row = {
            "case_id": self.case["case_id"],
            "model": "gpt-4o-mini",
            "source": self.case["source"],
            "note": self.case["note"],
            "reference": self.case["truth"],
            "outputs": expected_outputs(self.case),
        }
        self.expected = expected_outputs(self.case)

    def corrupt(self, row):
        obj = json.loads(row["outputs"][1])
        first = obj["current"][0]
        ident = first["id"]
        before = first["ml_per_dose"]
        first["ml_per_dose"] = "99999"
        row["outputs"][1] = json.dumps(obj)
        return ident, before

    def test_early_repair_uses_exact_source_volume(self):
        row = copy.deepcopy(self.row)
        ident, expected = self.corrupt(row)
        plan = prepare(row)
        corrected = json.loads(plan["early"])
        current = next(x for x in corrected["current"] if x["id"] == ident)
        self.assertEqual(str(current["ml_per_dose"]), str(expected))
        control = json.loads(plan["final"])
        previous = next(x for x in control["current"] if x["id"] == ident)
        self.assertEqual(previous["ml_per_dose"], "99999")
        self.assertEqual(len(plan["early_patch"]["patched"]), 1)

    def test_no_repair_if_prerequisite_dose_wrong(self):
        row = copy.deepcopy(self.row)
        self.corrupt(row)
        obj = json.loads(row["outputs"][1])
        obj["current"][0]["dose_value"] = "99999"
        raw = json.dumps(obj)
        corrected, meta = safe_volume_patch(raw, row["source"], stage=2)
        self.assertEqual(json.loads(corrected)["current"][0]["ml_per_dose"], "99999")
        self.assertEqual(meta["patched"], [])
        self.assertTrue(meta["skipped_prerequisite_mismatch"])

    def test_final_only_alias_can_be_normalized_and_patched(self):
        row = copy.deepcopy(self.row)
        obj = json.loads(row["outputs"][5])
        for group in ("current", "historical"):
            for item in obj[group]:
                item["record_id"] = item.pop("id")
        obj["current"][0]["ml_per_dose"] = "99999"
        altered = json.dumps(obj)
        corrected, meta = safe_volume_patch(altered, row["source"], stage=6)
        self.assertTrue(meta["eligible"])
        self.assertTrue(meta["normalized"])
        self.assertEqual(len(meta["patched"]), 1)
        self.assertIn("id", json.loads(corrected)["current"][0])

    def test_missing_identity_cannot_be_forgiven(self):
        row = copy.deepcopy(self.row)
        obj = json.loads(row["outputs"][5])
        obj["current"][0].pop("id")
        raw = json.dumps(obj)
        corrected, meta = safe_volume_patch(raw, row["source"], stage=6)
        self.assertFalse(meta["eligible"])
        self.assertEqual(corrected, raw)

    def test_sham_and_early_same_stage2_when_no_error(self):
        plan = prepare(self.row)
        self.assertEqual(plan["early"], plan["final"])
        self.assertFalse(plan["early_patch"]["patched"])

    def test_exact_input_hash_is_frozen(self):
        with self.assertRaisesRegex(ValueError, "does not match frozen"):
            validate_study(b"not the recorded run")
        self.assertEqual(len(FROZEN_SHA256), 64)

    def test_four_calls_each_arm_and_recovery_after_interrupt(self):
        row = copy.deepcopy(self.row)
        self.corrupt(row)
        seen = []
        request_count = [0]

        def mock_call(model, messages, base_url, key, timeout, temperature):
            request_count[0] += 1
            seen.append(messages)
            # Each arm receives a whole new stage 3-6 sequence from fake outputs.
            return self.expected[2 + (request_count[0] - 1) % 4]

        with tempfile.TemporaryDirectory() as path:
            result_path = Path(path)/"results.jsonl"
            cp = Path(path)/"checkpoint.jsonl"
            kwargs = dict(model="gpt-4o-mini", base_url="fake://no-network",
                          api_key="NEVER_SENT", timeout=1, out=result_path,
                          checkpoint=cp, call=mock_call)
            first = execute([row], "sample-hash", **kwargs)
            self.assertEqual(request_count[0], 8)
            self.assertEqual(first["total_extra_model_calls"], 8)
            self.assertEqual(len([x for x in cp.read_text().splitlines() if x]), 8)
            self.assertEqual(len([x for x in result_path.read_text().splitlines() if x]), 1)
            self.assertNotEqual(seen[0][1]["content"], seen[4][1]["content"])
            self.assertNotIn(row["note"], seen[0][1]["content"])
            second = execute([row], "sample-hash", **kwargs)
            self.assertEqual(request_count[0], 8)
            self.assertEqual(first["experiment_id"], second["experiment_id"])
            self.assertEqual(result_path.read_text().count("\n"), 1)

    def test_resume_refuses_wrong_input(self):
        row = copy.deepcopy(self.row)
        with tempfile.TemporaryDirectory() as path:
            cp = Path(path)/"checkpoint.jsonl"
            out = Path(path)/"results.jsonl"
            calls = [0]
            def mock(model, messages, base_url, key, timeout, temperature):
                calls[0] += 1
                return self.expected[2 + (calls[0]-1) % 4]
            opts=dict(model="gpt-4o-mini",base_url="fake://api",api_key="x",
                      timeout=1,out=out,checkpoint=cp,call=mock)
            execute([row],"sample-hash",**opts)
            modified=copy.deepcopy(row)
            obj = json.loads(modified["outputs"][1])
            obj["current"][0]["ml_per_dose"] = "171717"
            modified["outputs"][1] = json.dumps(obj)
            with self.assertRaisesRegex(ValueError,"checkpoint does not match"):
                execute([modified],"sample-hash",**opts)


if __name__ == "__main__":
    unittest.main()
