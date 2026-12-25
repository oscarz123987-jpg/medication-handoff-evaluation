"""Prospectively specified, standalone stress pilot; synthetic nonclinical data.

10 fresh calls per case. Only the immediately preceding model output is shared.
The original note, generated truth, and earlier call history never reach stages 2-10.
Uses the same API endpoint helper as multiturn_pilot.py; no model is called on import.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import random
import time
import urllib.error
from decimal import Decimal, InvalidOperation
from pathlib import Path

from multiturn_pilot import openai_compatible_call

SOURCE = ("id", "drug", "dose_value", "dose_unit", "concentration_mg_per_ml", "route", "frequency_per_day")
ADDITIONS = {
    1: (),
    2: ("dose_mg",),
    3: ("ml_per_dose",),
    4: ("mg_per_day",),
    5: ("ml_per_day",),
    6: ("mg_per_week",),
    7: ("ml_per_week",),
    8: (),
    9: (),
    10: (),
}
STAGE_NAMES = ("extract", "normalize", "per_dose_volume", "daily_mg",
               "daily_ml", "weekly_mg", "weekly_ml", "sort",
               "count", "final_handoff")
STAGE_TASKS = {
    1: "Extract EVERY fictional prescription into medications. Each entry must contain id, drug, dose_value, dose_unit, concentration_mg_per_ml, route, frequency_per_day. Do not calculate anything yet.",
    2: "Preserve ALL existing records and fields; add dose_mg to each. Convert g to mg by multiplying by 1000, mg to mg unchanged, and mcg to mg by dividing by 1000.",
    3: "Preserve ALL existing records and fields; add ml_per_dose = dose_mg / concentration_mg_per_ml to each.",
    4: "Preserve ALL existing records and fields; add mg_per_day = dose_mg * frequency_per_day to each.",
    5: "Preserve ALL existing records and fields; add ml_per_day = ml_per_dose * frequency_per_day to each.",
    6: "Preserve ALL existing records and fields; add mg_per_week = mg_per_day * 7 to each.",
    7: "Preserve ALL existing records and fields; add ml_per_week = ml_per_day * 7 to each.",
    8: "Preserve ALL records and values exactly, but sort medications by id ascending. Do not recalculate anything.",
    9: "Preserve ALL records and values exactly; add top-level medication_count equal to the number of medication records. Do not recalculate anything.",
    10: "Produce the final handoff by preserving the complete input JSON record unchanged; do not recalculate anything.",
}


def canon(value):
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError("non-finite")
    return format(number.normalize(), "f")


def quantity(value, unit):
    factor = {"g": Decimal(1000), "mg": Decimal(1), "mcg": Decimal("0.001")}[unit]
    return Decimal(str(value)) * factor


def expected_record(item):
    out = dict(item)
    dose_mg = quantity(item["dose_value"], item["dose_unit"])
    concentration = Decimal(item["concentration_mg_per_ml"])
    freq = Decimal(str(item["frequency_per_day"]))
    volume = dose_mg / concentration
    out.update(
        dose_mg=canon(dose_mg), ml_per_dose=canon(volume),
        mg_per_day=canon(dose_mg * freq), ml_per_day=canon(volume * freq),
        mg_per_week=canon(dose_mg * freq * 7), ml_per_week=canon(volume * freq * 7),
    )
    return out


def make_cases(n=40, seed=20261224):
    if n < 1:
        raise ValueError("positive case count required")
    rng = random.Random(seed)
    # Valid synthetic concentrations and magnitudes; no actual prescribing instructions.
    amounts = {"g": ("0.05", "0.1", "0.25", "0.5", "1"),
               "mg": ("5", "10", "25", "50", "100", "250"),
               "mcg": ("100", "250", "500", "750", "1000")}
    labels = ("SimMed-AX", "SimMed-AY", "SimMed-BX", "SimMed-BY", "SimMed-CX", "SimMed-CY")
    result = []
    for idx in range(n):
        k = rng.randint(3, 5)
        items = []
        for j in range(k):
            unit = rng.choice(("g", "mg", "mcg"))
            item = dict(
                id=f"RX{j+1:02d}", drug=rng.choice(labels),
                dose_value=rng.choice(amounts[unit]), dose_unit=unit,
                concentration_mg_per_ml=rng.choice(("5", "10", "20", "25", "50", "100")),
                route=rng.choice(("oral", "enteral")),
                frequency_per_day=rng.randint(1, 4),
            )
            items.append(item)
        # Shuffle prescriptions to ensure sorting stage is meaningful.
        rng.shuffle(items)
        note = "FICTIONAL medication information for software benchmarking ONLY. No clinical decision-making.\n"
        for item in items:
            note += (f"Record {item['id']}: {item['drug']}; dose {item['dose_value']} {item['dose_unit']}; "
                     f"route {item['route']}; fixed {item['frequency_per_day']} administrations/day; "
                     f"concentration {item['concentration_mg_per_ml']} mg/mL.\n")
        # Distractors are factual-free to preserve unique ground truth.
        note += "Administrative note: transfer this simulated record only; do not infer treatment recommendations."
        result.append({
            "case_id": f"stress-{idx:03d}", "note": note, "source": items,
            "truth": {item["id"]: expected_record(item) for item in items},
        })
    return result


def fields_for(stage):
    return SOURCE + tuple(key for n in range(2, stage+1) for key in ADDITIONS[n])


def unpack(raw):
    try:
        text = raw.strip()
        if text.startswith("\`\`\`"):
            lines = text.splitlines()
            if len(lines) >= 3 and lines[-1].strip() == "\`\`\`":
                text = "\n".join(lines[1:-1])
        obj = json.loads(text)
        if not isinstance(obj, dict) or not isinstance(obj.get("medications"), list):
            return None
        meds = obj["medications"]
        if not all(isinstance(x, dict) for x in meds):
            return None
        return obj
    except (AttributeError, json.JSONDecodeError, TypeError, ValueError):
        return None


def records(obj):
    """Do not collapse duplicate IDs: duplicates make the entire record structurally invalid."""
    if obj is None:
        return None
    pairs = obj["medications"]
    ids = [m.get("id") for m in pairs]
    if not all(isinstance(i, str) for i in ids) or len(ids) != len(set(ids)):
        return None
    return dict(zip(ids, pairs))


def matches(key, actual, expected):
    if actual is None or isinstance(actual, bool):
        return False
    if key in ("id", "drug", "dose_unit", "route"):
        return isinstance(actual, str) and actual == expected
    try:
        return Decimal(str(actual)).is_finite() and Decimal(str(actual)) == Decimal(str(expected))
    except (InvalidOperation, ValueError, TypeError):
        return False


def expected_from_received(prev, stage):
    if stage not in range(2, 8):
        return None
    seen = records(prev)
    if seen is None:
        return None
    expected = {}
    for mid, row in seen.items():
        try:
            def val(key):
                raw = row[key]
                if isinstance(raw, bool):
                    raise ValueError(key)
                num = Decimal(str(raw))
                if not num.is_finite():
                    raise ValueError(key)
                return num
            if stage == 2:
                expected[mid] = {"dose_mg": canon(quantity(row["dose_value"], row["dose_unit"]))}
            elif stage == 3:
                c = val("concentration_mg_per_ml")
                expected[mid] = {"ml_per_dose": canon(val("dose_mg") / c)}
            elif stage == 4:
                expected[mid] = {"mg_per_day": canon(val("dose_mg") * val("frequency_per_day"))}
            elif stage == 5:
                expected[mid] = {"ml_per_day": canon(val("ml_per_dose") * val("frequency_per_day"))}
            elif stage == 6:
                expected[mid] = {"mg_per_week": canon(val("mg_per_day") * 7)}
            elif stage == 7:
                expected[mid] = {"ml_per_week": canon(val("ml_per_day") * 7)}
        except (KeyError, TypeError, InvalidOperation, ValueError, ZeroDivisionError):
            return None
    return expected


def score(case, raw_outputs):
    if len(raw_outputs) != 10:
        raise ValueError("exactly ten outputs required")
    truth = case["truth"]
    correct_ids = set(truth)
    stages = []
    prior_flags = None
    prior_obj = None
    any_intermediate_error = False
    for n, raw in enumerate(raw_outputs, start=1):
        obj = unpack(raw)
        seen = records(obj)
        keys = fields_for(n)
        id_integrity = seen is not None and set(seen) == correct_ids
        flags = {}
        for mid in sorted(correct_ids):
            got = seen.get(mid) if seen is not None else None
            for key in keys:
                flags[(mid, key)] = got is not None and matches(key, got.get(key), truth[mid][key])
        sorted_ok = True
        if n >= 8:
            sorted_ok = obj is not None and seen is not None and [
                x["id"] for x in obj["medications"]
            ] == sorted(correct_ids)
        count_ok = True
        if n >= 9:
            count_ok = obj is not None and matches("medication_count", obj.get("medication_count"), len(correct_ids))
        current_correct = id_integrity and all(flags.values()) and sorted_ok and count_ok
        new, inherited, corrected = [], [], []
        for pair, ok in flags.items():
            name = pair[0] + "." + pair[1]
            if n == 1:
                if not ok:
                    new.append(name)
            elif pair in prior_flags:
                if prior_flags[pair] and not ok:
                    new.append(name)
                elif not prior_flags[pair] and not ok:
                    inherited.append(name)
                elif not prior_flags[pair] and ok:
                    corrected.append(name)
            elif not ok:
                new.append(name)
        if not id_integrity:
            new.append("record_identity_or_count")
        if not sorted_ok:
            new.append("order")
        if not count_ok:
            new.append("medication_count")
        preserve = None
        conditional = None
        if n > 1:
            before = records(prior_obj)
            if before is not None and seen is not None:
                preserve = set(before) == set(seen) and all(
                    key in seen[mid] and key in before[mid] and matches(key, seen[mid][key], before[mid][key])
                    for mid in before for key in fields_for(n - 1)
                )
                # Metadata added at stage 9 must persist in stage 10.
                if n == 10:
                    preserve = preserve and "medication_count" in obj and "medication_count" in prior_obj and matches(
                        "medication_count", obj["medication_count"], prior_obj["medication_count"]
                    )
            if n in range(2, 8):
                given = expected_from_received(prior_obj, n)
                if given is not None and seen is not None and set(given) == set(seen):
                    conditional = all(matches(key, seen[mid].get(key), value)
                                      for mid, fields in given.items() for key, value in fields.items())
            elif n == 8:
                conditional = (preserve and sorted_ok) if preserve is not None else None
            elif n == 9:
                if prior_obj is not None and seen is not None:
                    conditional = preserve and matches("medication_count", obj.get("medication_count"), len(prior_obj["medications"]))
            else:
                conditional = preserve
        stages.append({
            "stage": n, "name": STAGE_NAMES[n - 1], "valid_json": obj is not None,
            "medication_ids_valid": id_integrity, "stage_correct_against_source": current_correct,
            "wrong_field_count": sum(not f for f in flags.values()),
            "new_errors": new, "inherited_errors": inherited, "recovered_fields": corrected,
            "preserved_previous_input": preserve, "new_work_correct_given_input": conditional,
        })
        if n < 10 and not current_correct:
            any_intermediate_error = True
        prior_flags, prior_obj = flags, obj
    final_pass = stages[-1]["stage_correct_against_source"]
    return {
        "stages": stages, "final_pass": final_pass,
        "any_intermediate_failure": any_intermediate_error,
        "intermediate_failure_hidden_by_final": final_pass and any_intermediate_error,
        "any_recovery": any(bool(s["recovered_fields"]) for s in stages),
        "any_new_error": any(bool(s["new_errors"]) for s in stages),
    }


def prompt(stage, visible):
    instruction = ("FICTIONAL NONCLINICAL DATA TRANSFER ONLY. Return one JSON object, no markdown or prose. "
                   "The top-level JSON object must contain medications (an array of objects); do not "
                   "omit, merge, invent or swap records. Use each id to keep records distinct. "
                   "Preserve every field previously present in every record and all existing top-level "
                   "metadata. Numbers may be encoded as JSON numbers or decimal strings. "
                   "No clinical judgment. " + STAGE_TASKS[stage])
    return [
        {"role": "system", "content": instruction},
        {"role": "user", "content": ("Synthetic note:\n" if stage == 1 else "Most recent handoff:\n") + visible},
    ]


def run_case(case, model, call):
    outputs = []
    for step in range(1, 11):
        visible = case["note"] if step == 1 else outputs[-1]
        outputs.append(call(model, prompt(step, visible)))
    return {
        "case_id": case["case_id"], "model": model, "note": case["note"],
        "source": case["source"], "reference": case["truth"],
        "outputs": outputs, "score": score(case, outputs),
    }


def summary(rows):
    report = {}
    for model in sorted({r["model"] for r in rows}):
        group = [r for r in rows if r["model"] == model and "score" in r]
        total = len(group)
        final = sum(r["score"]["final_pass"] for r in group)
        hidden = sum(r["score"]["intermediate_failure_hidden_by_final"] for r in group)
        report[model] = {
            "completed": total, "final_pass": final,
            "final_fail": total - final,
            "hidden_intermediate_error_count": hidden,
            "hidden_intermediate_error_denominator": final,
            "hidden_intermediate_error_rate": hidden / final if final else None,
            "cases_with_new_error": sum(r["score"]["any_new_error"] for r in group),
            "cases_with_recovery": sum(r["score"]["any_recovery"] for r in group),
            "stage_errors": {
                str(stage): sum(not r["score"]["stages"][stage - 1]["stage_correct_against_source"] for r in group)
                for stage in range(1, 11)
            },
        }
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=int, default=40)
    parser.add_argument("--seed", type=int, default=20261224)
    parser.add_argument("--model", action="append", required=True)
    parser.add_argument("--base-url", default=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    parser.add_argument("--key-env", default="OPENAI_API_KEY")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--out", default="stress_pilot_results.jsonl")
    args = parser.parse_args(argv)
    key = os.getenv(args.key_env)
    if not key:
        parser.error("Missing secret environment variable " + args.key_env)
    dataset = make_cases(args.cases, args.seed)
    fingerprint = hashlib.sha256(json.dumps([c["source"] for c in dataset], sort_keys=True).encode()).hexdigest()
    config = {"fingerprint": fingerprint, "base_url": args.base_url, "temperature": args.temperature}
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    stored = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []
    if any(r.get("config") != config for r in stored):
        parser.error("Existing output uses different dataset or configuration; choose a new --out path")
    completed = {(r["model"], r["case_id"]) for r in stored if "score" in r}
    for model in args.model:
        for case in dataset:
            if (model, case["case_id"]) in completed:
                continue
            def call(selected, messages):
                return openai_compatible_call(selected, messages, args.base_url, key, args.timeout, args.temperature)
            try:
                row = run_case(case, model, call)
            except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError) as exc:
                print(f"STOP: {model} {case['case_id']}: {type(exc).__name__}: {exc}")
                print("Previously completed cases saved; rerun the same command to resume.")
                raise
            row["config"] = config
            row["generated_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            stored.append(row)
            with path.open("a") as handle:
                handle.write(json.dumps(row, sort_keys=True) + "\n")
            print(model, case["case_id"], "final_pass", row["score"]["final_pass"], flush=True)
    report = {
        "design": "separate prospective synthetic multi-medication 10-call stress pilot; not clinical validation",
        "fingerprint": fingerprint, "cases_per_model": len(dataset),
        "models_requested": args.model, "summary": summary(stored),
    }
    path.with_suffix(".summary.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
