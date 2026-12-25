"""Shared, fixed contract for an outer MedHELM request containing an inner six-call episode."""
import json

PROTOCOL = "synthetic_medication_handoff.v1"
HARNESS = "handoff/harness"

def check_envelope(value):
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object handoff envelope")
    if value.get("handoff_protocol") != PROTOCOL:
        raise ValueError("Unknown handoff protocol")
    if not isinstance(value.get("note"), str) or not value["note"]:
        raise ValueError("Missing synthetic note")
    for field in ("evaluated_model", "evaluated_model_deployment"):
        name=value.get(field)
        if not isinstance(name,str) or not name or name==HARNESS:
            raise ValueError("Missing or invalid "+field)
    return value
