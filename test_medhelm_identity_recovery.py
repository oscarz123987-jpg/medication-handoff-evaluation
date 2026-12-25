"""Unit tests for ID recovery using exact accepted previous handoff only."""
import copy
import unittest

from medhelm_identity_recovery import restore_ids, IdentityRecoveryError
from role_handoff_pilot import make_cases


class IdentityRecoveryTests(unittest.TestCase):
    def setUp(self):
        source=make_cases(1,20261225)[0]["source"]
        self.prior=copy.deepcopy(source)
        self.observed=copy.deepcopy(source)

    def test_missing_id_restored_without_truth(self):
        for group in ("current","historical"):
            for row in self.observed[group]:
                row.pop("id")
        out,events=restore_ids(self.observed,self.prior)
        self.assertEqual(out,self.prior)
        self.assertEqual(len(events),sum(len(x) for x in self.prior.values()))
        self.assertNotIn("id",self.observed["current"][0])

    def test_duplicate_fingerprint_is_rejected(self):
        self.prior["current"][1]=dict(self.prior["current"][0],id="different")
        with self.assertRaisesRegex(IdentityRecoveryError,"ambiguous"):
            restore_ids(self.observed,self.prior)

    def test_changed_source_fact_rejected(self):
        self.observed["current"][0].pop("id")
        self.observed["current"][0]["drug"]="INVENTED"
        with self.assertRaisesRegex(IdentityRecoveryError,"one-to-one"):
            restore_ids(self.observed,self.prior)

    def test_no_recovery_by_order(self):
        self.observed["current"].reverse()
        for rec in self.observed["current"]:
            rec.pop("id")
        out,events=restore_ids(self.observed,self.prior)
        self.assertEqual(
            {x["id"] for x in out["current"]},
            {x["id"] for x in self.prior["current"]})
        self.assertEqual(len(events),len(self.prior["current"]))

    def test_existing_wrong_id_is_never_overridden(self):
        self.observed["current"][0]["id"]="C99"
        with self.assertRaisesRegex(IdentityRecoveryError,"conflicts"):
            restore_ids(self.observed,self.prior)

    def test_group_count_mismatch_is_rejected(self):
        self.observed["current"].pop()
        with self.assertRaisesRegex(IdentityRecoveryError,"length"):
            restore_ids(self.observed,self.prior)

    def test_exact_physical_numeric_format_is_matched(self):
        self.observed["current"][0]["dose_value"]=float(self.observed["current"][0]["dose_value"])
        self.observed["current"][0].pop("id")
        out,_=restore_ids(self.observed,self.prior)
        self.assertEqual(out["current"][0]["id"],self.prior["current"][0]["id"])

if __name__=="__main__":
    unittest.main()
