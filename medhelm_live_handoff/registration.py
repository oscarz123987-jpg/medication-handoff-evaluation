"""Local-only registration for an editable MedHELM checkout.

Used as a helper in a narrow and reversible integration. Does NOT edit Microsoft
or MedHELM upstream repos or silently install anything without invocation.
"""
from __future__ import annotations
import argparse
from pathlib import Path

SENTINEL = "MEDICATION_HANDOFF_ADAPTER_REGISTRATION"

def install(adapter_factory_path):
    target=Path(adapter_factory_path)
    original=target.read_text()
    if SENTINEL in original:
        return False
    needle="        else:\n            raise ValueError(f\"Invalid adaptation method: {method}\")"
    if needle not in original:
        raise RuntimeError("Unknown MedHELM AdapterFactory layout; refuse automatic patch")
    patch=(
        "        elif method == \"medication_handoff\":  # "+SENTINEL+"\n"
        "            from medhelm_live_handoff.adapter import MedicationHandoffLiveAdapter\n"
        "            adapter = MedicationHandoffLiveAdapter(adapter_spec, tokenizer_service)\n"
        +needle
    )
    target.write_text(original.replace(needle,patch))
    return True

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--medhelm-root",required=True)
    args=parser.parse_args()
    root=Path(args.medhelm_root).expanduser()
    target=root/"src/helm/benchmark/adaptation/adapters/adapter_factory.py"
    if not target.is_file():
        parser.error("Missing MedHELM editable source at "+str(target))
    print("registered" if install(target) else "already registered")

if __name__=="__main__":
    main()
