"""Post-hoc, non-destructive diagnostic for Condition C's id -> record_id drift.

The predeclared strict scorer remains unchanged. This analysis was designed AFTER
observing GPT-4.1 role-001. Only a narrowly documented stage-5/6 alias is tried.
This is not a preregistered result, clinical finding, or evidence of causal recovery.
No API calls. Source JSONL is never modified.
"""
import argparse
import copy
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from role_handoff_pilot import parse_json, score

ELIGIBLE_STAGES = (5, 6)
ALIAS = "record_id"
CANON = "id"


def normalize_stage(raw):
    """Return (canonicalized JSON string or original, events, issue).

    Only normalize when every affected object has an unambiguous valid string
    record_id, and no object has BOTH id and record_id. All values and group
    memberships remain untouched. On any ambiguity preserve the entire raw stage.
    """
    obj = parse_json(raw)
    if not isinstance(obj, dict):
        return raw, [], "non_json_or_non_object"
    candidate = copy.deepcopy(obj)
    events = []
    for group in ("current", "historical"):
        records = candidate.get(group)
        if not isinstance(records, list):
            return raw, [], "missing_or_nonlist_group"
        for index, record in enumerate(records):
            if not isinstance(record, dict):
                return raw, [], "nonobject_record"
            if CANON in record and ALIAS in record:
                return raw, [], "both_id_and_record_id"
            if CANON not in record:
                value = record.get(ALIAS)
                if not isinstance(value, str) or not value:
                    return raw, [], "missing_or_invalid_identity"
                record[CANON] = record.pop(ALIAS)
                events.append({
                    "group": group, "index": index, "identity": value,
                    "change": "record_id_to_id",
                })
            elif not isinstance(record[CANON], str) or not record[CANON]:
                return raw, [], "invalid_canonical_identity"
    # Check duplicate IDs, including cross-group; do NOT merge or fix.
    ids = [record[CANON] for group in ("current", "historical")
           for record in candidate[group]]
    if len(set(ids)) != len(ids):
        return raw, [], "duplicate_identity_after_alias"
    return json.dumps(candidate, ensure_ascii=False, sort_keys=True), events, None


def audit_row(row):
    """Recompute both scores from raw outputs, retaining frozen original result."""
    original_outputs = row["outputs"]
    if not isinstance(original_outputs, list) or len(original_outputs) != 6:
        raise ValueError("Expected six saved model outputs")
    case = {"truth": row["reference"]}
    strict = score(case, original_outputs)
    saved = row.get("score")
    if saved is not None and saved != strict:
        raise ValueError("Frozen saved strict score differs from current strict scorer")
    transformed = list(original_outputs)
    decisions = []
    for stage in ELIGIBLE_STAGES:
        transformed[stage-1], changes, issue = normalize_stage(original_outputs[stage-1])
        decisions.append({
            "stage": stage,
            "alias_records": len(changes),
            "alias_events": changes,
            "normalization_issue": issue,
            "strict_scorable": strict["stages"][stage-1]["scorable"],
        })
    alternate = score(case, transformed)
    return {
        "model": row["model"], "case_id": row["case_id"],
        "strict": {
            "final_pass": strict["final_pass"],
            "stage_status": [s["correct_against_source"] for s in strict["stages"]],
            "unscorable_stages": strict["invalid_stage_count"],
            "intermediate_failure_hidden_by_final": strict["final_pass_intermediate_failure"],
        },
        "posthoc_alias": {
            "final_pass": alternate["final_pass"],
            "stage_status": [s["correct_against_source"] for s in alternate["stages"]],
            "unscorable_stages": alternate["invalid_stage_count"],
            "intermediate_failure_hidden_by_final": alternate["final_pass_intermediate_failure"],
            "any_observed_error": alternate["any_observed_error"],
            "any_observed_correction": alternate["any_observed_correction"],
            "stage_wrong_fields": {
                str(i+1): s["wrong_fields"] for i, s in enumerate(alternate["stages"])
            },
            "stage_structural_issues": {
                str(i+1): s["structural_issue"] for i, s in enumerate(alternate["stages"])
            },
        },
        "alias_diagnostics": decisions,
        "raw_outputs_sha256": [hashlib.sha256(raw.encode()).hexdigest() for raw in original_outputs],
    }


def summarize(items):
    output = {}
    for model in sorted({r["model"] for r in items}):
        group = [r for r in items if r["model"] == model]
        repaired = [r for r in group if r["strict"]["final_pass"] is None
                    and r["posthoc_alias"]["final_pass"] is not None]
        def count_status(key, state):
            return sum(r[key]["final_pass"] is state for r in group)
        output[model] = {
            "completed": len(group),
            "strict_final_pass": count_status("strict", True),
            "strict_final_wrong": count_status("strict", False),
            "strict_final_unscorable": count_status("strict", None),
            "posthoc_final_pass": count_status("posthoc_alias", True),
            "posthoc_final_wrong": count_status("posthoc_alias", False),
            "posthoc_final_unscorable": count_status("posthoc_alias", None),
            "unscorable_final_resolved_by_documented_alias": len(repaired),
            "cases_with_identity_key_renaming": sum(
                any(d["alias_records"] > 0 for d in r["alias_diagnostics"]) for r in group
            ),
            "renamed_record_fields": sum(
                d["alias_records"] for r in group for d in r["alias_diagnostics"]
            ),
            "posthoc_cases_with_scored_factual_discrepancy": sum(
                r["posthoc_alias"]["any_observed_error"] for r in group
            ),
            "posthoc_cases_with_scored_correction": sum(
                r["posthoc_alias"]["any_observed_correction"] for r in group
            ),
            "posthoc_final_pass_with_earlier_failure_numerator": sum(
                r["posthoc_alias"]["intermediate_failure_hidden_by_final"] is True for r in group
            ),
            "posthoc_final_pass_with_earlier_failure_denominator": sum(
                r["posthoc_alias"]["intermediate_failure_hidden_by_final"] is not None
                and r["posthoc_alias"]["final_pass"] is True for r in group
            ),
        }
        den=output[model]["posthoc_final_pass_with_earlier_failure_denominator"]
        output[model]["posthoc_final_pass_with_earlier_failure_rate"] = (
            output[model]["posthoc_final_pass_with_earlier_failure_numerator"]/den
            if den else None
        )
    return output


def run(input_path, output_path):
    source=Path(input_path)
    target=Path(output_path)
    if source.resolve()==target.resolve():
        raise ValueError("Do not overwrite original saved model output")
    original_bytes=source.read_bytes()
    items=[]
    seen=set()
    for line in original_bytes.decode("utf-8").splitlines():
        if not line.strip():
            continue
        row=json.loads(line)
        key=(row["model"], row["case_id"])
        if key in seen:
            raise ValueError("Duplicate model/case in original JSONL: " + str(key))
        seen.add(key)
        items.append(audit_row(row))
    report={
        "study": "POSTHOC diagnostic after inspecting GPT-4.1 role-001; not prespecified",
        "source_file": source.name,
        "source_sha256": hashlib.sha256(original_bytes).hexdigest(),
        "scope": "stage 5/6 only: record_id to id, on unambiguous complete identity records",
        "limitations": [
            "Original strict scores and source JSONL remain unchanged.",
            "This is an exploratory, post-hoc sensitivity analysis; not independent confirmation.",
            "Strict schema deviations count as contract noncompliance even when aliased content is factually correct.",
            "Parser failures and unscorable records are not assumed to be clinical information errors.",
            "No causal attribution, patient data, clinical validation, or naturally recovered error asserted.",
        ],
        "summary": summarize(items),
        "case_audits": items,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="role_handoff_results.jsonl")
    parser.add_argument("--out", default="role_handoff_alias_audit.json")
    args=parser.parse_args()
    report=run(args.input,args.out)
    print(json.dumps({
        "study": report["study"],
        "source_sha256": report["source_sha256"],
        "summary": report["summary"],
    }, indent=2))


if __name__ == "__main__":
    main()
