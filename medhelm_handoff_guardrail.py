"""Conservative online structured-data gate for a six-stage synthetic handoff.

This is a NEW CANDIDATE POLICY, NOT AN EXPERIMENTAL RESULT.

No source note, truth, future output, or separate reference is consulted after
stage 1. Every mutation is derived ONLY from prior accepted stage data. A
rejected stage never becomes the next model input. The gate cannot determine
that an erroneous stage-1 extraction is correct; it protects observed data
integrity, not clinical correctness.

Policy:
  1 extract: establish source-field state (no external truth check).
  2 normalize: preserve input source fields; compute quantities deterministically.
  3 reconcile: preserve source+derived fields, ensure review_status is correct.
  4 text_handoff: require strict labeled text, parse and verify before accepting.
  5 reconstruct: allow narrowly defined posthoc aliases; verify full fields.
  6 final: same as stage 5, verify full fields.
On failed validation, record rejection and STOP / request separate retry; never
pass corrupted output downstream or silently copy a prior state and call it
a successful model step. This avoids "repairing" an unparseable record by guess.
"""
from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation

from role_handoff_pilot import (
    SOURCE, DERIVED, as_map, derive, equal, parse_json, parse_text,
)
from role_handoff_content_audit import normalize, parse_stream
from medhelm_identity_recovery import restore_ids, IdentityRecoveryError


class GuardrailRejection(ValueError):
    """A stage cannot be safely passed downstream."""


def dec(value):
    if isinstance(value, bool):
        raise GuardrailRejection("boolean numeric field")
    try:
        result = Decimal(str(value))
    except (ValueError, TypeError, InvalidOperation) as exc:
        raise GuardrailRejection("non numeric source field") from exc
    if not result.is_finite():
        raise GuardrailRejection("nonfinite number")
    return result


def require_records(obj):
    groups = as_map(obj)
    if groups is None or not all(groups[g] for g in ("current","historical")):
        raise GuardrailRejection("invalid, empty or duplicate structured identities")
    return groups


def source_equal(a, b):
    # Existing enum/amount equality is exact for this locked dataset.
    return all(key in a and key in b and equal(key,a[key],b[key])
               for key in SOURCE)


def validate_no_loss(before, after, *, require_derived=False):
    a, b = require_records(before), require_records(after)
    for group in ("current","historical"):
        if set(a[group]) != set(b[group]):
            raise GuardrailRejection(f"record identity/group loss in {group}")
        for ident, original in a[group].items():
            next_row = b[group][ident]
            if not source_equal(original,next_row):
                raise GuardrailRejection(f"source field changed for {ident}")
            if require_derived and group == "current":
                for key in DERIVED:
                    if key not in original or key not in next_row or not equal(
                        key, next_row[key], original[key]
                    ):
                        raise GuardrailRejection(f"derived field changed for {ident}")
            if require_derived and next_row.get("review_status") != group:
                raise GuardrailRejection(f"review status changed for {ident}")


def stage_object(raw, stage, previous=None, recovery_actions=None):
    if stage == 4:
        obj = parse_text(raw)
    elif stage >= 5:
        text, _, issue = normalize(raw)
        if issue == "missing_identity" and previous is not None:
            # Recovery is strictly limited to a UNIQUE full source-field match
            # against the immediately preceding ACCEPTED state. No truth,
            # order-based guesses, or patient data are consulted.
            fragments, syntax = parse_stream(raw)
            if syntax or len(fragments) != 1 or not isinstance(fragments[0], dict):
                raise GuardrailRejection("unsupported identity-recovery container")
            candidate = fragments[0]
            candidate = dict(candidate)
            for alias, group in (("current_medications","current"),
                                 ("historical_medications","historical")):
                if alias in candidate:
                    if group in candidate:
                        raise GuardrailRejection("conflicting group keys")
                    candidate[group] = candidate.pop(alias)
            try:
                obj, recovered = restore_ids(candidate, previous)
            except IdentityRecoveryError as exc:
                raise GuardrailRejection("missing identities not safely recoverable: "+str(exc)) from exc
            if recovery_actions is not None:
                for event in recovered:
                    recovery_actions.append({
                        "stage":stage,"id":event["id"],"field":"id",
                        "old":None,"new":event["id"],
                        "repair_method":"unique_prior_fingerprint",
                    })
        elif issue:
            raise GuardrailRejection(f"ambiguous or invalid JSON normalization: {issue}")
        else:
            obj = parse_json(text)
    else:
        obj = parse_json(raw)
    if obj is None:
        raise GuardrailRejection("not a supported structured record")
    require_records(obj)
    return obj


def check_stage(stage, raw, previous=None):
    """Return {accepted_text, actions} or throw GuardrailRejection.

    Use output from this function, NEVER the raw response, as the next input.
    A model's stage-4 text is allowed to be text; it is also validated against
    the last accepted stage-3 JSON before proceeding.
    """
    if stage not in range(1,7):
        raise ValueError("unknown stage")
    actions=[]
    obj = stage_object(raw, stage, previous=previous, recovery_actions=actions)
    if stage > 1:
        if previous is None:
            raise GuardrailRejection("previous accepted state required")
        prev_obj = previous if isinstance(previous,dict) else stage_object(previous,stage-1)
        validate_no_loss(prev_obj,obj,require_derived=stage>=3)
    if stage>=2:
        for row in obj["current"]:
            ident=row["id"]
            # The required arithmetic is a deterministic transformation of
            # the observed previous structured data; this is not clinical advice.
            reference=next(r for r in prev_obj["current"] if r["id"]==ident)
            # Distinguish source and newly derived values. Rebuild BOTH derived
            # fields deterministically, but only from verified source fields.
            try:
                ideal=derive(reference)
            except (ValueError,KeyError,TypeError,ZeroDivisionError) as exc:
                raise GuardrailRejection("cannot derive finite normalized dose") from exc
            for field in DERIVED:
                if field not in row or not equal(field,row[field],ideal[field]):
                    actions.append({"stage":stage,"id":ident,"field":field,
                                    "old":row.get(field),"new":ideal[field]})
                    row[field]=ideal[field]
        if stage >= 3:
            for group in ("current","historical"):
                for row in obj[group]:
                    if row.get("review_status") != group:
                        raise GuardrailRejection(f"wrong review status in {group}")
    if stage == 4:
        # stage4 is required to be text; report raw text validated, while also
        # exposing a canonical parsed state used for the stage5 integrity check.
        accepted=raw
    else:
        accepted=json.dumps(obj,sort_keys=True,ensure_ascii=False)
    return {"accepted_text":accepted,"structured":obj,"actions":actions,
            "stage":stage,"rejected":False}


class HandoffGuardrail:
    """Stateful gate; errors do not mutate last accepted state."""
    def __init__(self):
        self.last=None
        self.stage=0
        self.events=[]

    def accept(self, stage, raw):
        if stage != self.stage+1:
            raise GuardrailRejection("stages must be in sequence")
        try:
            result=check_stage(stage,raw,self.last["structured"] if self.last else None)
        except GuardrailRejection as exc:
            self.events.append({"stage":stage,"event":"rejected","reason":str(exc)})
            raise
        self.last=result
        self.stage=stage
        self.events.extend({"event":"deterministic_repair",**x} for x in result["actions"])
        return result["accepted_text"]


def replay_diagnostics(saved_case):
    """Offline DIAGNOSTICS only: cannot simulate what later calls would produce.

    IMPORTANT: After an offline 'fix', next recorded output was generated from
    the UNFIXED predecessor. We therefore inspect only through the first
    rejection or first edit; NEVER count final outcome as counterfactual.
    """
    gate=HandoffGuardrail()
    for i, raw in enumerate(saved_case["outputs"],1):
        try:
            gate.accept(i,raw)
        except GuardrailRejection:
            return {"case_id":saved_case["case_id"],
                    "status":"rejected_before_downstream","at_stage":i,
                    "events":gate.events}
        if any(x["event"]=="deterministic_repair" for x in gate.events):
            return {"case_id":saved_case["case_id"],
                    "status":"first_intervention_requires_fresh_downstream_calls",
                    "at_stage":i,"events":gate.events}
    return {"case_id":saved_case["case_id"],"status":"fully_accepted_original_trace",
            "at_stage":6,"events":gate.events}
