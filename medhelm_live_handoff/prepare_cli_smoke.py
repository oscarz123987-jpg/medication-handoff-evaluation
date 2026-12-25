"""Prepare isolated, local-only MedHELM CLI replay smoke configuration.

Writes a NEW scratch config directory; patches ONLY the disposable editable
MedHELM checkout's adapter factory. Does not touch upstream GitHub or paid APIs.
"""
import argparse
from pathlib import Path
from medhelm_live_handoff.registration import install

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--medhelm-root",required=True)
    ap.add_argument("--config-root",required=True)
    ap.add_argument("--guarded",action="store_true",help="Use candidate guarded client in isolated smoke config")
    args=ap.parse_args()
    root=Path(args.medhelm_root).resolve()
    config=Path(args.config_root).resolve()
    factory=root/"src/helm/benchmark/adaptation/adapters/adapter_factory.py"
    if not factory.exists():
        ap.error("MedHELM checkout missing AdapterFactory")
    applied=install(factory)
    config.mkdir(parents=True,exist_ok=True)
    target=config/"model_deployments.yaml"
    if target.exists():
        ap.error("Refusing to overwrite existing model_deployments.yaml")
    client = ("medhelm_live_handoff.guarded_client.MedicationHandoffGuardedClient"
              if args.guarded else "medhelm_live_handoff.client.MedicationHandoffLiveClient")
    target.write_text(f"""model_deployments:
  - name: handoff/harness
    model_name: handoff/harness
    tokenizer_name: simple/tokenizer1
    max_sequence_length: 8192
    client_spec:
      class_name: {client}
  - name: handoff/replay
    model_name: handoff/replay
    tokenizer_name: simple/tokenizer1
    max_sequence_length: 8192
    client_spec:
      class_name: medhelm_live_handoff.synthetic_replay_client.SyntheticReplayClient
""")
    print("smoke config",target,"adapter factory modified",applied)

if __name__=="__main__":main()
