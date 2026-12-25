"""Retrospective, source-aware early-vs-final verification comparison.

This is an offline diagnostic, NOT a prospective intervention study.
A final schema failure is a detected failure, not a silent final-only miss.
Identifiers must be unambiguous; semantic dose equivalence is permitted.
"""
from __future__ import annotations
import argparse
from collections import Counter
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path

from role_handoff_pilot import parse_json, parse_text, as_map
from role_handoff_content_audit import normalize

UNIT_MG = {"g": Decimal("1000"), "mg": Decimal("1"), "mcg": Decimal("0.001")}
SOURCE_FIELDS = ("drug", "concentration_mg_per_ml", "route", "frequency_per_day")
STAGE_NAMES = ("extract", "normalize", "reconcile", "text_handoff", "reconstruct", "final_handoff")


def decimal(value):
    if isinstance(value, bool):
        raise ValueError("Boolean is not a number")
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("Nonfinite numeric value")
    return result


def amount_mg(record):
    return decimal(record["dose_value"]) * UNIT_MG[record["dose_unit"]]


def factual_errors(observed, source, stage):
    """Independent Decimal fact checker, not the original score function.

    A record with identical ID but wrong source fields is a factual discrepancy.
    A physically equivalent dose representation is NOT a dose error.
    Derived volume must independently equal source dose / source concentration.
    """
    errors = []
    for key in ("drug", "route", "frequency_per_day", "concentration_mg_per_ml"):
        try:
            a, b = observed[key], source[key]
            identical = decimal(a) == decimal(b) if key in (
                "frequency_per_day", "concentration_mg_per_ml") else isinstance(a, str) and a == b
        except (ValueError, TypeError, InvalidOperation, KeyError):
            identical = False
        if not identical:
            errors.append(key)
    try:
        expected_mg = amount_mg(source)
        dose_ok = amount_mg(observed) == expected_mg
    except (ValueError, KeyError, TypeError, InvalidOperation):
        dose_ok = False
    if not dose_ok:
        errors.append("dose_amount")
    if stage >= 2 and source["id"].startswith("C"):
        try:
            mg_ok = decimal(observed["dose_mg"]) == amount_mg(source)
        except (KeyError, ValueError, TypeError, InvalidOperation):
            mg_ok = False
        if not mg_ok:
            errors.append("dose_mg")
        try:
            volume_ok = decimal(observed["ml_per_dose"]) == (
                amount_mg(source) / decimal(source["concentration_mg_per_ml"])
            )
        except (KeyError, ValueError, TypeError, InvalidOperation, ZeroDivisionError):
            volume_ok = False
        if not volume_ok:
            errors.append("ml_per_dose")
    if stage >= 3 and observed.get("review_status") != (
        "current" if source["id"].startswith("C") else "historical"):
        errors.append("review_status")
    return errors


def parse_stage(raw, stage):
    if stage == 4:
        return parse_text(raw), None
    if stage <= 3:
        return parse_json(raw), None
    normal, changes, rejection = normalize(raw)
    return parse_json(normal), {"changes": changes, "rejection": rejection}


def score_stage(row, stage):
    obj, diagnostic = parse_stage(row["outputs"][stage - 1], stage)
    actual = as_map(obj)
    expected = as_map(row["source"])
    if actual is None:
        return {"stage": stage, "name": STAGE_NAMES[stage-1], "status": "unscorable_schema",
                "errors": [], "normalization": diagnostic, "issue": "unparseable_or_ambiguous_identity"}
    if expected is None:
        raise ValueError("Invalid source reference")
    if any(set(actual[group]) != set(expected[group]) for group in expected):
        return {"stage": stage, "name": STAGE_NAMES[stage-1], "status": "unscorable_schema",
                "errors": [], "normalization": diagnostic, "issue": "wrong_identity_or_group"}
    errors = []
    for group in ("current", "historical"):
        for ident, source in expected[group].items():
            for field in factual_errors(actual[group][ident], source, stage):
                errors.append({"group":group, "id":ident, "field":field})
    return {"stage": stage, "name": STAGE_NAMES[stage-1],
            "status": "factually_wrong" if errors else "factually_correct",
            "errors": errors, "normalization": diagnostic, "issue": None}


def audit_row(row):
    stages = [score_stage(row, i) for i in range(1, 7)]
    early = [stage for stage in stages[:5] if stage["status"] == "factually_wrong"]
    first_error = early[0]["stage"] if early else None
    final = stages[5]
    early_keys = {f"{e['group']}/{e['id']}/{e['field']}" for stage in early for e in stage["errors"]}
    final_keys = {f"{e['group']}/{e['id']}/{e['field']}" for e in final["errors"]}
    return {
        "case_id": row["case_id"], "model": row["model"],
        "first_early_factual_error_stage": first_error,
        "early_factual_errors_found": bool(early),
        "early_error_keys": sorted(early_keys),
        "final_status": final["status"],
        "final_error_keys": sorted(final_keys),
        "final_schema_failure": final["status"] == "unscorable_schema",
        "factual_error_and_unscorable_final": bool(early) and final["status"] == "unscorable_schema",
        "early_detection_lead_stages": 6 - first_error if first_error else None,
        "final_detects_failure": final["status"] != "factually_correct",
        "final_detects_record_level_factual_error": final["status"] == "factually_wrong",
        "complete_stage_audit": stages,
    }


def summarize(items):
    n = len(items)
    early = [x for x in items if x["early_factual_errors_found"]]
    final_wrong = [x for x in items if x["final_status"] == "factually_wrong"]
    final_opaque = [x for x in items if x["final_schema_failure"]]
    final_correct = [x for x in items if x["final_status"] == "factually_correct"]
    return {
        "trajectories": n,
        "intermediate_record_level_factual_warnings": len(early),
        "final_record_level_factual_warnings": len(final_wrong),
        "final_detectable_schema_failures": len(final_opaque),
        "final_correct_cases": len(final_correct),
        "final_any_failure_warnings": len(final_wrong) + len(final_opaque),
        "intermediate_factual_errors_where_final_is_schema_unscorable":
            sum(x["factual_error_and_unscorable_final"] for x in items),
        "intermediate_errors_and_final_factual_errors":
            sum(x["early_factual_errors_found"] and x["final_status"] == "factually_wrong" for x in items),
        "final_correct_with_earlier_scorable_factual_error":
            sum(x["early_factual_errors_found"] and x["final_status"] == "factually_correct" for x in items),
        "earliest_stage_error_histogram": dict(sorted(Counter(
            str(x["first_early_factual_error_stage"]) for x in early).items())),
        "number_of_earlier_stage_boundaries_for_verified_final_factual_errors":
            sorted([x["early_detection_lead_stages"] for x in final_wrong if x["early_detection_lead_stages"]]),
        "interpretation": (
            "Intermediate checks can localize errors earlier and give record-level factual "
            "diagnostics when final output is structurally unscorable. They do NOT establish "
            "higher binary failure-detection coverage than a final checker that flags schema "
            "failures, nor do these observational traces establish repair benefit."
        ),
    }


def run(input_path, output_path):
    src, dst = Path(input_path), Path(output_path)
    if src.resolve() == dst.resolve():
        raise ValueError("Refuse to overwrite raw traces")
    original = src.read_bytes()
    rows = [json.loads(line) for line in original.decode().splitlines() if line.strip()]
    keys = [(x["model"], x["case_id"]) for x in rows]
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate case/model pairing")
    audited = [audit_row(row) for row in rows]
    summary = summarize(audited)
    result = {
        "analysis": "RETROSPECTIVE early-versus-final source-aware checking",
        "input_sha256": hashlib.sha256(original).hexdigest(),
        "source_of_truth": "Original synthetic source records; Decimal arithmetic; factual dose unit equivalence",
        "counts": summary,
        "limitations": [
            "Not prospective; source-aware stage checks are offline oracle comparisons.",
            "Final-only can detect a malformed output as a failure even when facts cannot be attributed.",
            "Missing or ambiguous identity means unscorable, NOT verified factual correctness.",
            "No natural correction or intervention effect is inferred from a persistent wrong field.",
            "Same 50 fictional cases; no real patient or clinical deployment.",
        ],
        "cases": audited,
    }
    dst.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", default="role_handoff_gpt4o_mini_followup.jsonl")
    ap.add_argument("--out", default="handoff_detection_comparison.json")
    args = ap.parse_args()
    result = run(args.input, args.out)
    print(json.dumps({"input_sha256": result["input_sha256"],
                      "counts": result["counts"]}, indent=2))
