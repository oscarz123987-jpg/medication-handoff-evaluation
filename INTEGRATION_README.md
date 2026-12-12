# MedHELM execution verified — December 12, 2026

The installed MedHELM 0.9.0 runner loaded the custom scenario and metric, executed five `simple/model1` dummy-model requests, and wrote five per-instance results. All five dummy responses were correctly classified as invalid JSON handoffs. This is expected dummy-backend behavior, not five clinical-model failures.

A separate check passed all 20 existing authored fixtures through real HELM RequestState, ScenarioState and Metric.evaluate aggregation. It recovered the original counts: 10 trajectories with intermediate errors, 5 final errors and 5 recovered trajectories, with zero checker false alarms. No mocked HELM classes were used. These remain authored-fixture results; neither run evaluates attention monitoring.

Receipts: `INTEGRATION_RECEIPT.json` (CLI execution) and `INTEGRATION_FIXTURE_RECEIPT.json` (structured fixtures). Original inputs and detector code are unchanged. The original `VERIFICATION.json` describes the earlier standalone-only state; `PACKAGE_MANIFEST.json` hashes the extended package. All seven original tests pass, and `pip check` reports no broken requirements.

## Reproduce in a clean environment

```sh
python3 -m venv integration_env
integration_env/bin/python -m pip install '.[medhelm]'
integration_env/bin/python -m unittest discover -s . -q
integration_env/bin/python integration_fixture_check.py
PYTHONPATH=. integration_env/bin/medhelm-run \
  --plugins helm_handoff_run_specs \
  --run-entries synthetic_medication_handoff_development:model=simple/model1,model_deployment=simple/model1 \
  --suite handoff_echo_smoke --max-eval-instances 5 \
  --output-path integration_output --local-path integration_service \
  --disable-cache --exit-on-error
```

Use an empty output directory for an independent rerun; preserve the supplied execution artifacts. `integration_requirements.lock.txt` records the environment actually tested on macOS ARM, Python 3.10. Other platforms may need a fresh dependency resolution.

The framework writes scenario state, custom aggregate stats and per-instance stats under `integration_output/runs/handoff_echo_smoke/`. HELM trial-level aggregation reports means; original counts are independently summed from per-instance statistics in the fixture receipt. Do not treat a trial-mean sum as a case count.

The package exposes the optional run-spec entry point for installed use. The verified invocation above uses explicit plugin import/PYTHONPATH; clean-wheel entry-point auto-discovery has not separately been tested.

No hosted API, credentials, base-model weights, clinical LLM, attention monitor, or existing reserved dataset was used. No PR was opened and no maintainer adoption is claimed. The next scientific step remains actual model-generated handoffs plus a task-compatible, separately calibrated internal monitor compared with source verification at every boundary.
