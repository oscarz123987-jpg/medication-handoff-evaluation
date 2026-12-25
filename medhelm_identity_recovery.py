"""Conservative identity recovery using ONLY a previously accepted model handoff.

Use only after verifying that the entire prior structured state was accepted.
Never match by order alone, drug name alone, an outside truth/reference record,
or a heuristic similarity score. Full six-source-field fingerprints must be
unique within each group, and a recovered identity must match the prior output.
The event is tagged as MIDDLEWARE reconstruction, not model-retained identity.

This is a candidate operational policy, not a correction of frozen benchmark
model outputs. Original strict statistics must remain unchanged.
"""
from __future__ import annotations
from decimal import Decimal, InvalidOperation


class IdentityRecoveryError(ValueError):
    pass


FINGERPRINT = ("drug","dose_value","dose_unit","concentration_mg_per_ml",
               "route","frequency_per_day")
NUMERIC = {"dose_value","concentration_mg_per_ml","frequency_per_day"}


def key_for(row):
    if not isinstance(row,dict):
        raise IdentityRecoveryError("not a record object")
    result = []
    for field in FINGERPRINT:
        if field not in row or isinstance(row[field],bool):
            raise IdentityRecoveryError("missing/invalid identity fingerprint field: "+field)
        value = row[field]
        if field in NUMERIC:
            try:
                value = Decimal(str(value))
                if not value.is_finite():
                    raise ValueError("non-finite")
            except (ValueError, TypeError, InvalidOperation) as exc:
                raise IdentityRecoveryError("invalid numeric fingerprint: "+field) from exc
        elif not isinstance(value,str):
            raise IdentityRecoveryError("invalid categorical fingerprint: "+field)
        result.append(value)
    return tuple(result)


def restore_ids(observed, previous):
    """Returns (copied normalized object, recovery events).

    Requires the same two groups and same record counts. A missing id is
    recoverable only if EXACTLY one source-field fingerprint matches one
    previously accepted record. Reject collisions, duplicates and changed
    identities. Existing id/record_id aliases are validated, not overwritten.
    """
    if not isinstance(observed,dict) or not isinstance(previous,dict):
        raise IdentityRecoveryError("expected two structured dictionaries")
    if set(("current","historical"))-set(observed):
        raise IdentityRecoveryError("missing group")
    from copy import deepcopy
    new=deepcopy(observed)
    events=[]
    for group in ("current","historical"):
        before=previous.get(group)
        after=new.get(group)
        if not isinstance(before,list) or not isinstance(after,list) or len(before)!=len(after):
            raise IdentityRecoveryError("group length/structure mismatch: "+group)
        identifiers={}
        used=set()
        for record in before:
            ident=record.get("id") if isinstance(record,dict) else None
            if not isinstance(ident,str) or not ident:
                raise IdentityRecoveryError("previous state lacks stable identity")
            fp=key_for(record)
            if fp in identifiers:
                raise IdentityRecoveryError("ambiguous previous fingerprints: "+group)
            identifiers[fp]=ident
        for record in after:
            fp=key_for(record)
            inferred=identifiers.get(fp)
            if inferred is None or inferred in used:
                raise IdentityRecoveryError("no one-to-one prior identity match: "+group)
            supplied_id=record.get("id")
            alias=record.get("record_id")
            if supplied_id is not None and alias is not None:
                raise IdentityRecoveryError("conflicting id keys")
            supplied=supplied_id if supplied_id is not None else alias
            if supplied is not None and supplied != inferred:
                raise IdentityRecoveryError("existing identity conflicts with previous state")
            if supplied is None:
                events.append({"kind":"recovered_missing_id_from_prior_handoff",
                               "group":group,"id":inferred})
            elif supplied_id is None:
                events.append({"kind":"canonicalized_prior_id_alias",
                               "group":group,"id":inferred})
            record.pop("record_id",None)
            record["id"]=inferred
            used.add(inferred)
        if used!=set(identifiers.values()):
            raise IdentityRecoveryError("incomplete one-to-one identity coverage")
    return new,events
