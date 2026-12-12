# Synthetic medication-information handoff demonstration

**Update December 12:** MedHELM 0.9.0 execution is now verified; see `INTEGRATION_README.md` and `INTEGRATION_RECEIPT.json`. The earlier integration-pending notes below describe the original standalone release.

This is a 20-case development engineering fixture, not a clinical benchmark result or a MedHELM contribution already accepted upstream. No patients, real drug regimens, model inference, attention scores, training, calibration, or reserved partitions are used. Drug identifiers and routes are deliberately fictional. Amounts test information preservation, not medically appropriate prescribing.

## Run

From this folder:

```sh
python3 demo.py
python3 -m unittest discover -s . -q
```

The generated `results.json` records every case and two explicit controls. Ten trajectories are clean (including equivalent g/mg conversions). Ten have authored drug, unit, quantity, arithmetic, or omission errors; five recover before the final stage and five persist. Labels use a separate rational-arithmetic implementation, while the direct verifier uses decimal arithmetic. This is independently computed ground truth, not independent reviewer adjudication.

On these authored fixtures, the final-only checker flags 5/10 error trajectories; applying the same source-aware checker at every boundary flags 10/10. Both flag 0/10 clean trajectories. These numbers validate the endpoint implementation only. The recovered errors were deliberately authored: do not present them as naturally occurring LLM errors or evidence that attention monitoring helps. Ten clean cases cannot validate a low population false-alarm rate.

## MedHELM bridge

`medhelm_plugin.py` supplies a `Scenario` subclass and `Metric` subclass following the upstream interface. Add this folder to PYTHONPATH in an existing MedHELM environment and use these class names in a run spec:

- `medhelm_plugin.MedicationHandoffScenario`
- `medhelm_plugin.MedicationHandoffMetric`

The prompt contains the original source only; injected trajectories, intended error categories and labels never enter model input. It asks a model to return three structured stages. The custom metric records intermediate preservation, recovery, final correctness and invalid-output frequency. Invalid output is reported separately rather than counted as a clean trajectory. The framework's `valid` split here identifies only these new public development fixtures, not any existing reserved validation dataset.

The bridge has been syntax checked but **not run inside an installed MedHELM environment**. No compatible local checkout/onboarding results were found within the permitted research directory. A run-spec registration and framework integration smoke test remain before claiming a working MedHELM run. Never claim the standalone tests establish framework compatibility.

## Attention comparison still needed

The original frozen attention detector targets numbered arithmetic procedures, not this JSON handoff format. Do not silently reuse its thresholds, named instruction regions, or 0.5B heads on another model. Its existing evidence does not establish a handoff detector. Actual internal monitoring needs a separately checked stage/token adapter and task-specific development features, then independent calibration. Score alarms only after their input stage has been emitted and strictly before final completion; do not let future stages leak into earlier alarms.

Compare internal monitoring and its union against the source-aware checker applied at **every boundary**, not just final-only checking. Retain separate counts for persistent errors, errors later corrected, earlier alerts, false alarms, and invalid outputs. A recovered discrepancy is not automatically a clinically harmful event. Do not interpret differences among these 20 authored fixtures as a superiority test.

Before model capture: freeze model revision, inputs, stage schema, token alignment, compute cap, calibration allocation and threshold rule. Use new task-specific calibration sources separate from evaluated sources. This engineering demonstration contains no calibration partition and fits no thresholds. Existing study protocols, calibration/confirmation sets and test data remain untouched.

## Upstream sources inspected

- https://medhelm.org/adding_new_scenarios
- https://raw.githubusercontent.com/stanford-crfm/helm/main/src/helm/benchmark/scenarios/scenario.py
- https://raw.githubusercontent.com/stanford-crfm/helm/main/src/helm/benchmark/metrics/metric.py

Upstream interfaces were inspected on December 12, 2026; a pinned installed version and integration receipt are still required. No PR, publication, outreach or external account changes were made.
