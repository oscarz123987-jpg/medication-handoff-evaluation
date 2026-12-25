"""Fixed-input paired intervention experiment for six-call synthetic handoffs.

Two ARMS, each using exactly four fresh model calls (stages 3-6):
  EARLY: repair source-verified stage-2 volumes before stage 3.
  FINAL: leave stage-2 volumes unchanged; after stage 6, apply the SAME
         source-aware deterministic volume corrector to the final output.
Both use the same stage-1/2 saved model prefix. A stronger final-only
comparator is permitted unambiguous documented schema aliases at stage 6.

This is an exploratory experiment on previously analyzed cases, NOT independent
confirmation. Checks are external to the model; no source/ground truth is put
in model-facing prompts after stage 1. All 50 cases are included. Results,
including failures, are recorded separately without modifying the source data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
import urllib.error
from decimal import Decimal
from pathlib import Path

from multiturn_pilot import openai_compatible_call
from role_handoff_pilot import (
    make_cases, parse_json, as_map, derive, equal, prompt, score
)
from role_handoff_content_audit import normalize

FROZEN_SHA256 = "6e653a31e813389defe9fa08cba3358822860cde05cc2523e89bca01bf8a8d2a"
ARMS = ("early", "final")
STAGES = (3, 4, 5, 6)
CONTRACT = "paired_early_vs_final_volume_repair_v1"
SOURCE_FIELDS = ("id", "drug", "dose_value", "dose_unit",
                 "concentration_mg_per_ml", "route", "frequency_per_day")


def sha256(value):
    return hashlib.sha256(value).hexdigest()


def decode_and_check(raw, reference, stage):
    """Permit aliases only at the final step, preserving invalid as invalid."""
    if stage == 2:
        parsed = parse_json(raw)
        changes = []
        issue = None if parsed is not None else "stage2_invalid_json"
    elif stage == 6:
        canonical, changes, issue = normalize(raw)
        parsed = parse_json(canonical) if issue is None else None
    else:
        raise ValueError("Only intervention boundaries 2 and 6 supported")
    actual = as_map(parsed)
    source = as_map(reference)
    if source is None:
        raise ValueError("Invalid independent source")
    if actual is None:
        return None, changes, issue or "unscorable_identity"
    if any(set(actual[group]) != set(source[group]) for group in source):
        return None, changes, "wrong_record_identity_or_group"
    return parsed, changes, None


def safe_volume_patch(raw, reference, stage):
    """Patch ONLY wrong ml_per_dose when all prerequisite facts match source.

    No guessed IDs, missing records, mismatched dose data or dose_mg are repaired.
    A checked group may contain unrelated wrong fields, left unchanged.
    For stage 6 the final-only control may canonicalize known schema aliases,
    which makes it a deliberately STRONGER, not artificially weaker, baseline.
    """
    parsed, format_events, issue = decode_and_check(raw, reference, stage)
    if issue is not None:
        return raw, {"eligible": False, "reason": issue,
                     "patched": [], "normalized": False}
    source = as_map(reference)
    edited = []
    skipped = []
    for group in ("current", "historical"):
        for record in parsed[group]:
            identity = record["id"]
            original = source[group][identity]
            if group != "current":
                continue
            prereqs = all(
                field in record and equal(field, record[field], original[field])
                for field in SOURCE_FIELDS
            ) and (
                "dose_mg" in record
                and equal("dose_mg", record["dose_mg"], derive(original)["dose_mg"])
            )
            if not prereqs:
                skipped.append(identity)
                continue
            expected = derive(original)["ml_per_dose"]
            if not equal("ml_per_dose", record.get("ml_per_dose"), expected):
                before = record.get("ml_per_dose")
                record["ml_per_dose"] = expected
                edited.append({"record_id": identity, "field": "ml_per_dose",
                               "previous_value": before, "correct_value": expected})
    # Normalize BOTH arms' stage-2 input in the SAME way, whether edited or not.
    # The final comparator is allowed to normalize the known, unambiguous aliases.
    result = json.dumps(parsed, sort_keys=True, ensure_ascii=False)
    return result, {"eligible": True, "reason": None, "patched": edited,
                    "skipped_prerequisite_mismatch": skipped,
                    "normalized": bool(format_events), "format_events": format_events}


def prepare(row):
    """Frozen common stage-2 input and optional early correction."""
    if len(row["outputs"]) != 6:
        raise ValueError("Saved baseline must contain six stage outputs")
    raw = row["outputs"][1]
    shared, shared_meta = safe_volume_patch(raw, row["source"], stage=2)
    # In order for control and intervention to have the SAME format and text,
    # undo any volume edits in the control by using a canonicalized raw object.
    parsed = parse_json(raw)
    if parsed is not None:
        common = json.dumps(parsed, sort_keys=True, ensure_ascii=False)
    else:
        common = raw
    if shared_meta.get("eligible") and not shared_meta["patched"]:
        assert shared == common
    return {"final": common, "early": shared, "early_patch": shared_meta,
            "common_stage2_sha256": sha256(common.encode())}


def validate_study(raw_bytes, expected_hash=FROZEN_SHA256):
    digest = sha256(raw_bytes)
    if expected_hash and digest != expected_hash:
        raise ValueError(
            f"Input SHA-256 {digest} does not match frozen {expected_hash}. "
            "Refuse mismatched data rather than silently changing cohorts.")
    rows = [json.loads(line) for line in raw_bytes.decode().splitlines() if line.strip()]
    if len(rows) != 50:
        raise ValueError("Expected exactly 50 frozen cases")
    if {r["case_id"] for r in rows} != {f"role-{i:03d}" for i in range(50)}:
        raise ValueError("Frozen case IDs do not match expected 50-case population")
    if any(r.get("model") != "gpt-4o-mini" for r in rows):
        raise ValueError("Frozen source is GPT-4o-mini only")
    cases = {c["case_id"]: c for c in make_cases(50, 20261225)}
    for row in rows:
        expected = cases[row["case_id"]]
        if row["source"] != expected["source"] or row["note"] != expected["note"]:
            raise ValueError("Original source/note differs from deterministic case")
        if row["reference"] != expected["truth"]:
            raise ValueError("Original reference differs from deterministic case")
    return rows, digest


def resume_events(path, config_id, allowed):
    data = {}
    if not path.exists():
        return data
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if event.get("experiment_id") != config_id:
            raise ValueError("Checkpoint from different experiment configuration")
        key = (event.get("case_id"), event.get("arm"), event.get("stage"))
        if key in data:
            raise ValueError(f"Duplicate checkpoint event {key}")
        if key not in allowed:
            raise ValueError(f"Unexpected checkpoint event {key}")
        if not isinstance(event.get("output"), str):
            raise ValueError("Missing checkpoint output")
        data[key] = event
    return data


def execute(rows, digest, *, model, base_url, api_key, timeout, out,
            checkpoint, temperature=0, call=openai_compatible_call):
    if model != "gpt-4o-mini" or temperature != 0:
        raise ValueError("Model and temperature frozen for this study")
    config = {"contract": CONTRACT, "source_sha256": digest,
              "model": model, "temperature": temperature, "base_url": base_url}
    experiment_id = sha256(json.dumps(config, sort_keys=True).encode())
    allowed = {(row["case_id"], arm, stage)
               for row in rows for arm in ARMS for stage in STAGES}
    completed = resume_events(checkpoint, experiment_id, allowed)
    checkpoint.parent.mkdir(parents=True, exist_ok=True)

    output_rows = []
    for index, row in enumerate(rows):
        plan = prepare(row)
        outcomes = {}
        # Deterministically alternate arm execution order across cases.
        arm_order = ARMS if index % 2 == 0 else tuple(reversed(ARMS))
        for arm in arm_order:
            outputs = list(row["outputs"][:2])
            visible = plan[arm]
            outputs[1] = visible
            for stage in STAGES:
                key = (row["case_id"], arm, stage)
                messages = prompt(stage, visible)
                if key in completed:
                    event = completed[key]
                    if event["input_sha256"] != sha256(visible.encode()):
                        raise ValueError("Stored checkpoint does not match model-visible input")
                    text = event["output"]
                else:
                    text = call(model, messages, base_url, api_key, timeout, temperature)
                    if not isinstance(text, str):
                        raise ValueError("Model call must produce text")
                    event = {"experiment_id": experiment_id, "case_id": row["case_id"],
                             "arm": arm, "stage": stage, "input_sha256": sha256(visible.encode()),
                             "output": text, "recorded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
                    with checkpoint.open("a") as handle:
                        handle.write(json.dumps(event, sort_keys=True) + "\n")
                    completed[key] = event
                outputs.append(text)
                visible = text
            assert len(outputs) == 6
            final_raw = outputs[5]
            final_patch = None
            if arm == "final":
                outputs[5], final_patch = safe_volume_patch(final_raw, row["source"], stage=6)
            from handoff_detection_comparison import score_stage
            check = score_stage({"outputs": outputs, "source": row["source"]}, stage=6)
            strict = score({"truth": row["reference"]}, outputs)
            outcomes[arm] = {
                "raw_generated_final": final_raw,
                "after_policy_final": outputs[5],
                "final_check": check, "strict_final": strict["final_pass"],
                "outputs": outputs[2:], "final_patch": final_patch,
            }
        output_rows.append({
            "case_id": row["case_id"], "model": model,
            "experiment_id": experiment_id, "source_sha256": digest,
            "stage2_policy": plan["early_patch"],
            "baseline_stage2_sha256": sha256(row["outputs"][1].encode()),
            "common_stage2_sha256": plan["common_stage2_sha256"],
            "arm_results": outcomes,
        })
        # Complete case outputs are rewritten atomically; a hard interruption
        # can always resume from the per-model-call append-only checkpoint.
        tmp = out.with_suffix(out.suffix + ".partial")
        tmp.write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in output_rows))
        tmp.replace(out)
        print(row["case_id"], "early", outcomes["early"]["final_check"]["status"],
              "final", outcomes["final"]["final_check"]["status"], flush=True)

    report = summarize(output_rows)
    report["experiment_id"] = experiment_id
    report["source_sha256"] = digest
    out.with_suffix(".summary.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report


def summarize(rows):
    states = {}
    for arm in ARMS:
        statuses = [r["arm_results"][arm]["final_check"]["status"] for r in rows]
        strict = [r["arm_results"][arm]["strict_final"] for r in rows]
        states[arm] = {
            "cases": len(rows),
            "semantically_correct_and_scorable": statuses.count("factually_correct"),
            "semantically_wrong": statuses.count("factually_wrong"),
            "unscorable_schema": statuses.count("unscorable_schema"),
            "strict_final_correct": sum(s is True for s in strict),
            "strict_final_wrong": sum(s is False for s in strict),
            "strict_final_unscorable": sum(s is None for s in strict),
            "model_calls": len(rows) * 4,
        }
    a, b = "early", "final"
    early_good = [r["arm_results"][a]["final_check"]["status"] == "factually_correct" for r in rows]
    final_good = [r["arm_results"][b]["final_check"]["status"] == "factually_correct" for r in rows]
    return {
        "design": "EXPLORATORY prospective stage intervention on an already observed synthetic 50-case cohort",
        "primary": "paired final factually correct AND scorable; unscorable counts as failure",
        "arms": states,
        "early_better_cases": [r["case_id"] for r, e, f in zip(rows, early_good, final_good) if e and not f],
        "final_better_cases": [r["case_id"] for r, e, f in zip(rows, early_good, final_good) if f and not e],
        "both_correct": sum(e and f for e, f in zip(early_good, final_good)),
        "neither_correct": sum(not e and not f for e, f in zip(early_good, final_good)),
        "stage2_volume_repair_cases": sum(bool(r["stage2_policy"].get("patched")) for r in rows),
        "total_extra_model_calls": 8 * len(rows),
        "limitations": [
            "Existing cohort and failure modes inspected before this intervention study.",
            "Comparison is not a new held-out confirmation; no clinical validation.",
            "Both policies receive the same source-aware deterministic checker ONCE.",
            "Each arm makes four new, independently generated downstream model calls.",
            "The final-only control may normalize unambiguous known schema aliases.",
            "Do not infer a causal mechanism from observed stage-wise persistence alone.",
            "Report changed correct cases as well as corrected wrong cases.",
        ],
    }



def plan_only(rows, digest):
    """Offline, no-key preflight; verifies every frozen case before paid calls."""
    prepared = [prepare(row) for row in rows]
    final = [safe_volume_patch(row["outputs"][5], row["source"], stage=6)[1]
             for row in rows]
    result = {
        "status": "PLAN_ONLY_NO_MODEL_CALLS",
        "source_sha256": digest,
        "cases": len(rows),
        "stage2_repair_eligible": sum(p["early_patch"]["eligible"] for p in prepared),
        "stage2_volume_repair_cases": sum(bool(p["early_patch"]["patched"]) for p in prepared),
        "stage2_volume_fields_repaired": sum(len(p["early_patch"]["patched"]) for p in prepared),
        "final_only_repair_eligible": sum(p["eligible"] for p in final),
        "final_only_volume_repair_cases": sum(bool(p.get("patched")) for p in final),
        "final_only_volume_fields_repaired": sum(len(p.get("patched", [])) for p in final),
        "planned_model_calls": 8 * len(rows),
        "note": "Diagnostic planning counts only; no downstream policy outcomes measured.",
    }
    return result

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", default="role_handoff_gpt4o_mini_followup.jsonl")
    p.add_argument("--out", default="medhelm_intervention_results.jsonl")
    p.add_argument("--checkpoint", default="medhelm_intervention_checkpoints.jsonl")
    p.add_argument("--key-env", default="OPENAI_API_KEY")
    p.add_argument("--base-url", default=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument("--model", default="gpt-4o-mini")
    p.add_argument("--plan-only", action="store_true", help="No network, no credentials, preflight only")
    p.add_argument("--temperature", type=float, default=0.0)
    args = p.parse_args(argv)
    source = Path(args.input)
    out = Path(args.out)
    checkpoints = Path(args.checkpoint)
    if len({source.resolve(),out.resolve(),checkpoints.resolve()}) != 3:
        p.error("Source/checkpoint/output paths must be different")
    rows, digest = validate_study(source.read_bytes())
    if args.plan_only:
        print(json.dumps(plan_only(rows, digest), indent=2, sort_keys=True))
        return
    key = os.getenv(args.key_env)
    if not key:
        p.error(f"Missing private API key in {args.key_env}")
    print(f"Frozen SHA256={digest}; cases={len(rows)}, two arms x four downstream calls "
          f"= 400 requests maximum (minus completed checkpoints). "
          "Real-model API costs apply.", flush=True)
    report = execute(rows, digest, model=args.model, base_url=args.base_url,
                     api_key=key, timeout=args.timeout, out=out,
                     checkpoint=checkpoints, temperature=args.temperature)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
