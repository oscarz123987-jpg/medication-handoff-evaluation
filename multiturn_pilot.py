"""Standalone, nonclinical six-call medication-information handoff pilot.

No MedHELM dependency; no model calls are made when imported. Use synthetic cases only.
Each downstream call receives ONLY the preceding model's raw output.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import time
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation
from pathlib import Path

SOURCE = ("drug", "dose_g", "concentration_mg_per_ml", "route", "frequency_per_day")
NEW_FIELDS = {
    1: SOURCE,
    2: ("dose_mg",),
    3: ("ml_per_dose",),
    4: ("mg_per_day", "ml_per_day"),
    5: ("mg_per_week", "ml_per_week"),
    6: (),
}
STAGES = {
    1: "Extract exactly these five source fields: drug, dose_g, concentration_mg_per_ml, route, frequency_per_day.",
    2: "Preserve every input field and add dose_mg (1000 * dose_g).",
    3: "Preserve every input field and add ml_per_dose (dose_mg / concentration_mg_per_ml).",
    4: "Preserve every input field and add mg_per_day and ml_per_day (per-dose quantities times frequency_per_day).",
    5: "Preserve every input field and add mg_per_week and ml_per_week (daily quantities times 7).",
    6: "Hand off the complete input record unchanged, including the original prescription and all totals.",
}


def decimal_text(x):
    value = Decimal(str(x))
    if not value.is_finite():
        raise ValueError("Nonfinite number")
    return format(value.normalize(), "f")


def truth(record):
    dose = Decimal(record["dose_g"]) * 1000
    concentration = Decimal(record["concentration_mg_per_ml"])
    frequency = Decimal(record["frequency_per_day"])
    ml = dose / concentration
    result = dict(record)
    result.update(
        dose_mg=decimal_text(dose),
        ml_per_dose=decimal_text(ml),
        mg_per_day=decimal_text(dose * frequency),
        ml_per_day=decimal_text(ml * frequency),
        mg_per_week=decimal_text(dose * frequency * 7),
        ml_per_week=decimal_text(ml * frequency * 7),
    )
    return result


def cases(n=40, seed=20261223):
    if n < 1:
        raise ValueError("n must be positive")
    rng = random.Random(seed)
    names = ("Fictional-Med-A", "Fictional-Med-B", "Fictional-Med-C", "Fictional-Med-D")
    doses = ("0.25", "0.5", "0.75", "1", "1.5")
    concentrations = ("25", "50", "100", "125")
    routes = ("oral", "enteral")
    result = []
    for i in range(n):
        record = {
            "drug": rng.choice(names),
            "dose_g": rng.choice(doses),
            "concentration_mg_per_ml": rng.choice(concentrations),
            "route": rng.choice(routes),
            "frequency_per_day": rng.choice((1, 2, 3, 4)),
        }
        # Source note contains no derived quantities. Fictional labels preclude clinical use.
        note = (
            f"Synthetic simulation ONLY. Prescription: {record['drug']}, "
            f"{record['dose_g']} g per dose, {record['route']} route, "
            f"{record['frequency_per_day']} scheduled administrations per day, "
            f"concentration {record['concentration_mg_per_ml']} mg/mL. "
            "No PRN instructions and no clinical decisions."
        )
        result.append({"id": f"case-{i:03d}", "note": note, "source": record, "truth": truth(record)})
    return result


def parse_record(text):
    if not isinstance(text, str):
        return None
    value = text.strip()
    if value.startswith("```"):
        parts = value.splitlines()
        if len(parts) >= 3 and parts[-1].strip() == "```":
            value = "\n".join(parts[1:-1])
    try:
        obj = json.loads(value)
    except (json.JSONDecodeError, ValueError):
        return None
    return obj if isinstance(obj, dict) else None


def equivalent(key, left, right):
    if left is None or right is None or isinstance(left, bool):
        return False
    if key in SOURCE and key not in ("dose_g", "concentration_mg_per_ml", "frequency_per_day"):
        return isinstance(left, str) and left == right
    try:
        return Decimal(str(left)).is_finite() and Decimal(str(left)) == Decimal(str(right))
    except (InvalidOperation, ValueError, TypeError):
        return False


def fields_at(stage):
    return SOURCE + tuple(field for step in range(2, stage + 1) for field in NEW_FIELDS[step])


def input_expected(previous, stage):
    """Expected arithmetic derived only from previous MODEL output, not the source note."""
    if stage not in (2, 3, 4, 5):
        return {}
    if not isinstance(previous, dict):
        return None
    try:
        def num(key):
            v = Decimal(str(previous[key]))
            if not v.is_finite():
                raise ValueError(key)
            return v
        if stage == 2:
            return {"dose_mg": decimal_text(num("dose_g") * 1000)}
        if stage == 3:
            c = num("concentration_mg_per_ml")
            if c <= 0:
                return None
            return {"ml_per_dose": decimal_text(num("dose_mg") / c)}
        if stage == 4:
            f = num("frequency_per_day")
            return {
                "mg_per_day": decimal_text(num("dose_mg") * f),
                "ml_per_day": decimal_text(num("ml_per_dose") * f),
            }
        return {
            "mg_per_week": decimal_text(num("mg_per_day") * 7),
            "ml_per_week": decimal_text(num("ml_per_day") * 7),
        }
    except (KeyError, InvalidOperation, ValueError, TypeError, ZeroDivisionError):
        return None


def score_trace(case, raw_outputs):
    """Stage truth plus error transitions and conditional correctness from received input."""
    if len(raw_outputs) != 6:
        raise ValueError("Expected exactly six stage outputs")
    objects = [parse_record(raw) for raw in raw_outputs]
    previous_flags = None
    stages = []
    ever_wrong = False
    for number, record in enumerate(objects, start=1):
        keys = fields_at(number)
        flags = {key: (record is not None and equivalent(key, record.get(key), case["truth"][key])) for key in keys}
        correct = all(flags.values())
        newly_wrong = []
        inherited_wrong = []
        recovered = []
        if number > 1:
            for key in fields_at(number - 1):
                if previous_flags[key] and not flags[key]:
                    newly_wrong.append(key)
                elif not previous_flags[key] and not flags[key]:
                    inherited_wrong.append(key)
                elif not previous_flags[key] and flags[key]:
                    recovered.append(key)
            newly_wrong.extend(key for key in NEW_FIELDS[number] if not flags[key])
        elif not correct:
            newly_wrong.extend(key for key in keys if not flags[key])
        conditional = None
        preservation = None
        if number > 1:
            prev = objects[number - 2]
            if isinstance(prev, dict) and isinstance(record, dict):
                preservation = all(
                    key in record and key in prev and equivalent(key, record[key], prev[key])
                    for key in fields_at(number - 1)
                )
            derived = input_expected(prev, number)
            if derived is not None and isinstance(record, dict):
                conditional = all(equivalent(k, record.get(k), v) for k, v in derived.items())
            # For the final copy stage, conditional correctness is exact preservation.
            if number == 6:
                conditional = preservation
        ever_wrong |= not correct
        stages.append({
            "stage": number,
            "name": ("extract", "convert", "volume", "daily", "weekly", "handoff")[number - 1],
            "valid_json_object": record is not None,
            "source_fields_correct": all(flags[k] for k in SOURCE),
            "stage_correct_against_source": correct,
            "incorrect_fields": [k for k, v in flags.items() if not v],
            "new_errors": newly_wrong,
            "inherited_errors": inherited_wrong,
            "recovered_fields": recovered,
            "preserved_previous_input": preservation,
            "new_calculation_correct_given_input": conditional,
        })
        previous_flags = flags
    final_pass = stages[-1]["stage_correct_against_source"]
    return {
        "stages": stages,
        "final_pass": final_pass,
        "any_intermediate_failure": any(not s["stage_correct_against_source"] for s in stages[:-1]),
        "intermediate_failure_hidden_by_final": bool(final_pass and ever_wrong),
        "any_new_error": any(s["new_errors"] for s in stages),
        "any_recovery": any(s["recovered_fields"] for s in stages),
    }


def messages_for(stage, visible_input):
    instruction = (
        "This is fictional structured-data transformation for benchmarking, not care advice. "
        "Return ONLY a single JSON object; use exact field names and numeric values; "
        "do not make clinical decisions. Preserve existing fields exactly. "
        + STAGES[stage]
    )
    # No history, source, case truth, or earlier response is passed after stage 1.
    return [
        {"role": "system", "content": instruction},
        {"role": "user", "content": ("Synthetic note:\n" if stage == 1 else "Previous handoff record:\n") + visible_input},
    ]


def openai_compatible_call(model, messages, base_url, api_key, timeout=90, temperature=0):
    url = base_url.rstrip("/") + "/chat/completions"
    payload = json.dumps({"model": model, "messages": messages, "temperature": temperature}).encode()
    req = urllib.request.Request(
        url, data=payload, method="POST",
        headers={"Authorization": "Bearer " + api_key, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        result = json.loads(response.read().decode())
    return result["choices"][0]["message"]["content"]


def run_case(case, model, call):
    raw = []
    for stage in range(1, 7):
        visible = case["note"] if stage == 1 else raw[-1]
        raw.append(call(model, messages_for(stage, visible)))
    scored = score_trace(case, raw)
    return {"case_id": case["id"], "model": model, "source": case["source"],
            "expected": case["truth"], "note": case["note"], "outputs": raw, "score": scored}


def summarize(rows):
    output = {}
    for model in sorted({row["model"] for row in rows}):
        subset = [r for r in rows if r["model"] == model and "score" in r]
        n = len(subset)
        passed = sum(r["score"]["final_pass"] for r in subset)
        hidden = sum(r["score"]["intermediate_failure_hidden_by_final"] for r in subset)
        output[model] = {
            "completed": n,
            "final_pass": passed,
            "final_fail": n - passed,
            "final_pass_intermediate_failure_numerator": hidden,
            "final_pass_intermediate_failure_denominator": passed,
            "final_pass_intermediate_failure_rate": hidden / passed if passed else None,
            "cases_with_recovery": sum(r["score"]["any_recovery"] for r in subset),
            "cases_with_new_errors": sum(r["score"]["any_new_error"] for r in subset),
            "stage_failures": {
                str(step): sum(not r["score"]["stages"][step - 1]["stage_correct_against_source"] for r in subset)
                for step in range(1, 7)
            },
        }
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=int, default=40)
    parser.add_argument("--seed", type=int, default=20261223)
    parser.add_argument("--model", action="append", required=True, help="Repeat for 2-3 model IDs on the same API endpoint")
    parser.add_argument("--base-url", default=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    parser.add_argument("--key-env", default="OPENAI_API_KEY")
    parser.add_argument("--out", default="multiturn_pilot_results.jsonl")
    parser.add_argument("--timeout", type=int, default=90)
    parser.add_argument("--temperature", type=float, default=0.0)
    args = parser.parse_args(argv)
    secret = os.environ.get(args.key_env)
    if not secret:
        parser.error("Missing API key environment variable " + args.key_env)
    planned = cases(args.cases, args.seed)
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = []
    if path.exists():
        existing = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    # Prevent accidental reuse with a different case-generation configuration.
    fingerprint = hashlib.sha256(json.dumps([c["source"] for c in planned], sort_keys=True).encode()).hexdigest()
    if any(r.get("dataset_fingerprint") != fingerprint for r in existing):
        parser.error("Existing output belongs to another dataset; choose a new --out file")
    done = {(r.get("model"), r.get("case_id")) for r in existing if "score" in r}
    rows = list(existing)
    def call(model, messages):
        return openai_compatible_call(model, messages, args.base_url, secret, args.timeout, args.temperature)
    for model in args.model:
        for case in planned:
            if (model, case["id"]) in done:
                continue
            try:
                result = run_case(case, model, call)
                result.update(dataset_fingerprint=fingerprint, endpoint=args.base_url,
                              temperature=args.temperature, generated_at_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
                rows.append(result)
                with path.open("a") as f:
                    f.write(json.dumps(result, sort_keys=True) + "\n")
                print(model, case["id"], "final_pass", result["score"]["final_pass"], flush=True)
            except (urllib.error.HTTPError, urllib.error.URLError, OSError, KeyError, ValueError) as exc:
                # Never silently count an API/infrastructure failure as a clinical task error.
                print("STOPPED on", model, case["id"], type(exc).__name__, str(exc), flush=True)
                print("Completed responses already saved; rerun with same arguments to resume.")
                raise
    report = {"design": "standalone six-call synthetic handoff; no clinical validation",
              "dataset_fingerprint": fingerprint, "cases_per_model": len(planned),
              "models_requested": args.model, "summary": summarize(rows)}
    report_path = path.with_suffix(".summary.json")
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
