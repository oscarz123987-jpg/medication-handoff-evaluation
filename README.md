# Medication Handoff Evaluation

> **New proposed multi-turn pilot (December 2026):** [See the six-call standalone pilot](MULTITURN_PILOT.md), [runner](multiturn_pilot.py) and [offline tests](test_multiturn_pilot.py). This work is on a review branch. It implements separate LLM calls with only the previous stage's output visible, automatic synthetic-case ground truth, and stage-by-stage error propagation scoring. **The six-call baseline and ten-call stress pilot both completed with no detected errors on GPT-4.1 or GPT-4.1-mini, according to reported summaries. MedHELM has not accepted an upstream integration.**\n\nA reproducible research prototype for checking intermediate information errors, recovery and pre-completion warnings in synthetic medication-related workflows.

Final-answer scoring describes the endpoint. This project also evaluates the records and calculations produced along the way, comparing direct verification with a learned procedural-attention monitor.

**Follow-up stress evaluation:** The first real-model six-call pilot reported 40/40 completely correct records for both GPT-4.1 and GPT-4.1-mini, with no detected intermediate errors. We therefore added a separately specified [ten-call, 3–5-medication mixed-unit stress pilot](STRESS_PILOT.md) with [runner](stress_pilot.py) and [offline tests](test_stress_pilot.py). The completed ten-call stress pilot also reported zero detected errors (40/40 per model); its independently executed offline HAIME-style recount agreed on 80/80 final passes and zero field errors. Baseline and stress tests must be reported separately.\n\n**New integration candidate:** [Trace-level field-lineage evaluator](haime_trace_addon/README.md) with an offline HAIME-style job adapter, per-field error-transition reports, non-causal provenance caveats, a [candidate Azure Function wrapper](haime_trace_addon/azure_function/README.md), and [unit tests](test_haime_trace_addon.py). The public HAIME repo already supports custom evaluators; this is a narrow proposed addition, **not yet proven novel**, integrated upstream, or deployed.\n\n**Condition C, proposed for testing:** [Role-changing current/historical records and text handoff](ROLE_HANDOFF_PILOT.md) with [six-call runner](role_handoff_pilot.py) and [offline tests](test_role_handoff_pilot.py). This is a separate prespecified experiment; no real-model Condition C outcomes are claimed.\n\n**Proposed live MedHELM integration:** [medhelm_live_handoff/](medhelm_live_handoff/README.md) now contains a candidate six-call MedHELM Scenario, custom adapter, injected-AutoClient episode Client, framework Metric and run spec, plus isolated-call/registration tests. Unlike the historical one-call plugin, this is designed for **six separate model calls per MedHELM evaluation instance**. A **one-case fixture-replay integration has now passed inside a real MedHELM CLI**, with six nested requests and registered metrics; see [executed framework receipts](MEDHELM_CLI_RECEIPT.md). It has not been accepted upstream, run on a real model through MedHELM, or used in a clinical evaluation. Its local integration requires explicit registration described in the linked README.\n\n**Evidence follow-up (not yet run):** [Frozen 50-case GPT-4o-mini role-handoff protocol](NATURAL_ERROR_FOLLOWUP.md) and [independent, post-hoc content audit](role_handoff_content_audit.py) distinguish real medication-field changes from output-schema drift. The follow-up preserves the earlier zero-error findings and keeps strict scores unchanged.\n\n**Intermediate-vs-final detection comparison:** [Retrospective 50-case analysis](INTERMEDIATE_VS_FINAL_AUDIT.md) and [reproduction script](handoff_detection_comparison.py) distinguish 18 attributable stage-2 factual errors from 10 factually wrong finals and 21 final structural failures. The final checker flags all 31 final failures; intermediate verification provides earlier record-level localization, not proven higher binary failure coverage or improved repair.\n\n**MedHELM next evidence gate:** [Locked paired early-versus-final correction protocol](MEDHELM_INTERVENTION_PROTOCOL.md), [400-call budgeted runner](medhelm_intervention_comparison.py), and [offline integrity tests](test_medhelm_intervention_comparison.py). This is an **unrun exploratory intervention study** using frozen prior stage-1/2 model outputs, not evidence of improved reliability. Run `--plan-only` first without credentials or API cost.\n\n**Post-400-call next design (NOT YET validated on fresh inference):** [Guardrail and failure-analysis plan](MEDHELM_GUARDRAIL_NEXT.md), [stagewise integrity gate](medhelm_handoff_guardrail.py), [opt-in bounded-retry MedHELM client](medhelm_live_handoff/guarded_client.py), and [saved-trace forensic audit](medhelm_intervention_forensics.py). The prior 400-call trial found early-only correction **26/50** versus strong final-only correction **28/50**; do not claim a win.\n\n**Raw 400-call diagnostic:** [Deterministic ID recovery audit](MEDHELM_IDENTITY_RECOVERY_AUDIT.md) finds 19/50 early and 20/50 final-only stage-5 traces omitted all record IDs but otherwise retained unique six-field record fingerprints. [Recovery component](medhelm_identity_recovery.py) and [offline collision tests](test_medhelm_identity_recovery.py) now support explicit, source-free middleware provenance restoration. The frozen measured trial remains 26/50 early vs 28/50 final-only; retrospective ID-restored sensitivity results (43/50 vs 39/50) are **not** prospective model success rates.\n\n**Prospective next evidence gate (unrun):** [Frozen fresh 50-case protocol](MEDHELM_GUARDRAIL_PROSPECTIVE_PROTOCOL.md) and [credential-gated runner](medhelm_guardrail_prospective.py) compare an all-stage integrity/identity recovery guard with a strong final-only source-aware baseline. The runner defaults to *free plan-only*, checkpoints each paid call, counts every abort, and reports model-call cost. Maximum 900 calls including retries; do not call this a matched-cost trial or a proven win.\n\n## Current components

### 1. Synthetic handoff fixtures

[Twenty authored engineering examples](fixtures.json) test preservation of drug identifiers, quantities, units and arithmetic across three structured records. The examples include deliberately injected errors and recovery. Run `python3 demo.py` and `python3 -m unittest discover -s . -q`.

These fixtures test evaluation logic; their errors are not naturally generated by a language model. They use fictional identifiers and do not prescribe treatment.

### 2. Executed MedHELM integration

The optional [scenario and metric](medhelm_plugin.py) run in MedHELM 0.9.0. [Execution instructions](INTEGRATION_README.md), [framework receipt](INTEGRATION_RECEIPT.json) and [structured-fixture receipt](INTEGRATION_FIXTURE_RECEIPT.json) are provided. The original seven tests passed. The five-request CLI smoke test uses a dummy backend; it is a framework integration check, not a clinical-model evaluation.

### 3. Actual learned-attention comparison

A separate **numeric procedural lane** used the original Qwen2.5-0.5B-Instruct model and its 15 genuine frozen detector pairs. Sixty model-generated calibration examples preceded 20 separate development examples. Thresholds used the 46 correct calibration groups at a nominal 5% false-alarm target.

The 20 development examples contained four erroneous and sixteen correct trajectories:

| Method | Errors detected | False alarms among correct cases |
|---|---:|---:|
| Procedural-attention monitor | 3/4 | 0/16 |
| Adapted Lookback | 3/4 | 5/16 |
| Hidden-state probe | 0/4 | 2/16 |
| Operation guard | 4/4 | 0/16 |
| Exact source checker | 4/4 | 0/16 |
| Operation guard + attention | 4/4 | 0/16 |
| Exact source checker + attention | 4/4 | 0/16 |

Attention added **no detections or earlier warnings beyond the exact source checker** in this pilot. The sample is small: observed zero false alarms does not establish a low population false-alarm rate.

[Browse the model-generated outputs, scores and reproduction instructions](trace_gap_extension/README.md). The CPU recount needs no GPU or model download:

```sh
cd trace_gap_extension
python3 -m pip install -r requirements.txt
python3 verify_model_results.py
```

This reconstructs metrics from saved real-model predictions and risk arrays; it does not rerun the base model or re-extract attention. Numeric procedural monitoring and the JSON handoff scenario are separate task formats. The MedHELM JSON plugin does not automatically run the learned attention detector.

### 4. Optional intermediate-error metric

The [trace-gap extension](trace_gap_extension/trace_gap_metric.py) measures **intermediate failures among final-passing handoffs**: among scored trajectories with a source-consistent final record, what fraction had a source-inconsistent earlier record?

The extension retains numerator and denominator counts, reports invalid outputs separately, and leaves the rate undefined when no trajectory passes final validation. Four metric tests and a five-request MedHELM smoke run passed. [Integration and reproduction details](trace_gap_extension/README.md).

No final-correct/intermediate-wrong example was found among the 80 saved real-model outputs. The metric's capability is demonstrated with authored fixtures; a naturally recovered example remains an open evidence requirement. A corrected intermediate discrepancy is not automatically a harmful clinical event, particularly if it was private scratch work rather than a record consumed downstream.

## Research purpose and scope

The contribution is reusable trace-level evaluation infrastructure and an inspectable comparison of internal monitoring with direct source verification. The current evidence supports an executed engineering prototype and a small synthetic model-generated pilot, not clinical benefit, attention superiority over complete verification, or adoption by MedHELM.

The project is for research and benchmarking, not clinical decision-making or patient care. No patient data or existing reserved study partitions were used for these additions. Base-model weights are not distributed here.

## Original engineering demonstration

The original 20 fixtures, results, tests and execution receipts remain in place. Their historical documentation is preserved in [the original README](docs/fixture_demo_original_README.md). The old statement that attention comparison was still needed applies to that original JSON-only release; the newer numeric comparison is documented above and in `trace_gap_extension/`.
