"""Deterministic, domain-agnostic field lineage scoring for emitted structured traces.

A discrepancy's first observed stage is not proof of *causal* responsibility.
No LLM-as-judge and no clinical decision support. Requires references supplied
independently by the evaluation job.
"""
from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation

class TraceValidationError(ValueError):
    pass

def _require(condition, message):
    if not condition:
        raise TraceValidationError(message)

def _as_number(value):
    if isinstance(value, bool):
        return None
    try:
        val = Decimal(str(value))
        return val if val.is_finite() else None
    except (InvalidOperation, TypeError, ValueError):
        return None

def equal_value(value, expected):
    """Numbers compare numerically; categorical values use type-sensitive equality."""
    if isinstance(expected, bool):
        return isinstance(value, bool) and value is expected
    if isinstance(expected, (int, float, Decimal)) and not isinstance(expected, bool):
        lhs, rhs = _as_number(value), _as_number(expected)
        return lhs is not None and rhs is not None and lhs == rhs
    if isinstance(expected, str):
        return isinstance(value, str) and value == expected
    return type(value) is type(expected) and value == expected

def _records(raw, identity):
    if not isinstance(raw, list):
        return None, ["records_not_array"]
    keys = []
    for idx, rec in enumerate(raw):
        if not isinstance(rec, dict):
            return None, [f"record_{idx}_not_object"]
        key = rec.get(identity)
        if not isinstance(key, str) or not key:
            return None, [f"record_{idx}_bad_identity"]
        keys.append(key)
    if len(set(keys)) != len(keys):
        return None, ["duplicate_identity"]
    return dict(zip(keys, raw)), []

def score_trace(reference, stages, *, identity="id", fields_by_stage=None, numeric_fields=None):
    """Return lineage and conventional baselines for a fully observed trace.

    reference: list of expected object records, with stable string IDs
    stages: [{stage_id: str, records: [object,..]}] ordered emitted records
    fields_by_stage: sequence of fields expected to have been produced at each stage.
      Fields must be monotone, and the final stage must include all reference fields.
      If omitted, all reference fields are required at every stage.
    numeric_fields: optional set of field names for decimal-equivalent comparison
      when references are strings. Only use on genuinely numerical data.

    Missing/malformed records are invalid stages rather than fabricated evidence
    that any specific component introduced an incorrect value.
    """
    ref, errors = _records(reference, identity)
    _require(ref is not None, "Invalid reference: "+",".join(errors))
    _require(bool(ref), "Empty reference cannot establish lineage")
    keys = tuple(sorted(ref))
    _require(all(isinstance(x, dict) for x in stages) and len(stages) >= 2, "Need >=2 stage objects")
    names = [s.get("stage_id") for s in stages]
    _require(all(isinstance(name,str) and name for name in names) and len(names)==len(set(names)),
             "Stage IDs must be unique nonempty strings")
    allowed = {field for item in ref.values() for field in item if field != identity}
    _require(all(set(row)-{identity} == allowed for row in ref.values()),
             "All reference records must share a schema")
    _require(allowed, "Reference must contain scored fields")
    numeric_fields = set(numeric_fields or [])
    _require(numeric_fields <= allowed, "Numerical field not present in reference")
    if fields_by_stage is None:
        available=[set(allowed) for _ in stages]
    else:
        _require(len(fields_by_stage)==len(stages), "fields_by_stage length mismatch")
        available=[]
        prev=set()
        for fields in fields_by_stage:
            current=set(fields)
            _require(current <= allowed and prev <= current, "Stage schemas must be monotone subsets of reference")
            available.append(current)
            prev=current
        _require(available[-1]==allowed, "Final stage must score all reference fields")

    previous=None
    last_wrong={}  # identity,field -> {origin_stage, last_observed_value}
    episodes=[]
    results=[]
    missing_or_malformed=0
    for index, stage in enumerate(stages):
        current, issues=_records(stage.get("records"), identity)
        if current is not None and set(current)!=set(keys):
            issues.append("identity_set_mismatch")
        valid=not issues
        if not valid:
            missing_or_malformed+=1
        current_flags={}
        events=[]
        mismatch_count=0
        # Distinguish structural issues from field-level observations.
        if valid:
            for record_id in keys:
                for field in sorted(available[index]):
                    expected=ref[record_id][field]
                    raw=current[record_id].get(field)
                    observed=current[record_id]
                    if field not in observed:
                        correct=False
                    elif field in numeric_fields:
                        a,b=_as_number(raw),_as_number(expected)
                        correct=a is not None and b is not None and a==b
                    else:
                        correct=equal_value(raw,expected)
                    pair=(record_id,field)
                    current_flags[pair]=correct
                    if not correct:
                        mismatch_count+=1
                    if previous is None or pair not in previous:
                        if not correct:
                            last_wrong[pair]={"origin_stage":stage["stage_id"],"origin_index":index}
                            events.append({"kind":"first_observed_error","record_id":record_id,"field":field,
                                           "stage_id":stage["stage_id"]})
                    else:
                        was_correct=previous[pair]
                        if was_correct and not correct:
                            last_wrong[pair]={"origin_stage":stage["stage_id"],"origin_index":index}
                            events.append({"kind":"introduced_after_correct","record_id":record_id,"field":field,
                                           "stage_id":stage["stage_id"]})
                        elif not was_correct and correct:
                            began=last_wrong.pop(pair, None)
                            events.append({"kind":"correction","record_id":record_id,"field":field,
                                           "stage_id":stage["stage_id"],
                                           "first_observed_wrong_stage":began["origin_stage"] if began else None})
                            episodes.append({"record_id":record_id,"field":field,
                                             "first_observed_wrong_stage":began["origin_stage"] if began else None,
                                             "corrected_at":stage["stage_id"]})
                        elif not was_correct and not correct:
                            # 'inherited' here means wrong at consecutive observations,
                            # not demonstrated transmission causality.
                            events.append({"kind":"persisting_discrepancy","record_id":record_id,"field":field,
                                           "stage_id":stage["stage_id"]})
        stage_pass=valid and mismatch_count==0
        results.append({"stage_id":stage["stage_id"],"valid":valid,"issues":issues,
                        "correct_against_reference":stage_pass if valid else None,
                        "mismatched_fields":mismatch_count if valid else None,"events":events})
        previous=current_flags if valid else None
        if not valid:
            last_wrong.clear()
    final_pass=results[-1]["correct_against_reference"]
    earlier_wrong=any(r["correct_against_reference"] is False for r in results[:-1])
    any_invalid=any(not r["valid"] for r in results)
    return {
        "metrics":{
            "final_exact_match":final_pass,
            "stage_accuracy":sum(r["correct_against_reference"] is True for r in results)/len(results),
            "stage_validity_rate":sum(r["valid"] for r in results)/len(results),
            "final_pass_intermediate_failure":bool(final_pass is True and earlier_wrong) if not any_invalid else None,
            "first_observed_error_count":sum(e["kind"] in ("first_observed_error","introduced_after_correct")
                                               for r in results for e in r["events"]),
            "correction_event_count":sum(e["kind"]=="correction" for r in results for e in r["events"]),
            "persisting_discrepancy_count":sum(e["kind"]=="persisting_discrepancy"
                                                for r in results for e in r["events"]),
            "invalid_stage_count":missing_or_malformed,
        },
        "stages":results,
        "resolved_episodes":episodes,
        "limitations":[
            "Observed field transitions are not causal attribution.",
            "Invalid stages interrupt lineage; they are not guessed from later output.",
            "Exact reference comparison does not establish clinical validity.",
        ],
    }

def summarize(rows):
    """Counts and explicit denominators; no undefined zero denominators."""
    clean=[r["metrics"] for r in rows]
    return {
        "trajectories":len(clean),
        "final_pass":sum(m["final_exact_match"] is True for m in clean),
        "final_fail":sum(m["final_exact_match"] is False for m in clean),
        "final_invalid":sum(m["final_exact_match"] is None for m in clean),
        "final_pass_intermediate_failure_numerator":sum(m["final_pass_intermediate_failure"] is True for m in clean),
        "final_pass_intermediate_failure_denominator":sum(m["final_pass_intermediate_failure"] is not None and m["final_exact_match"] is True for m in clean),
        "first_observed_error_events":sum(m["first_observed_error_count"] for m in clean),
        "correction_events":sum(m["correction_event_count"] for m in clean),
        "invalid_stages":sum(m["invalid_stage_count"] for m in clean),
    }
