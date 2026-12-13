# Optional handoff-trace evaluation extension

This small prototype separates two questions: whether a final answer is correct and whether an earlier emitted handoff was source-consistent. It includes an optional MedHELM metric and a CPU-reproducible comparison using genuine saved attention-monitor outputs. It is not a clinically validated detector or an accepted upstream contribution.

## Progress against the four improvements

| Item | Status | Evidence |
|---|---|---|
| Real model-generated intermediate error hidden by a correct final answer | **Not demonstrated** | All80saved outputs were searched; no qualifying example was found. The20development cases contain4errors, all also visible to final numeric-answer scoring. |
| Actual attention-monitor comparison | **Done** | Genuine original15-pair learned monitor;60calibration/20development; saved risks reproduce the reported results. |
| Small optional integration | **Done** | Two small extension files; MedHELM0.9.0 executed5dummy-model requests; framework metric aggregation tested on existing fixtures. No framework fork or model weights needed. |
| Specific proposed metric | **Done** | `final_pass_intermediate_failure_rate`, defined below. Authored fixtures verify the implementation; they are not model-generated evidence. |

## Proposed metric

**Final-pass intermediate-failure rate** = number of scored handoff trajectories with a source-consistent final record and at least one source-inconsistent earlier record, divided by the number of scored trajectories with a source-consistent final record.

A zero denominator yields an undefined metric, not zero. Invalid or missing/multiple output completions are reported separately. Raw numerator and denominator statistics are retained per instance. Group ratios use HELM trial/context sums before trial reduction; split or perturbation contexts are not mixed.

Use this for records actually emitted for downstream consumption, not private reasoning scratch work. Recovery can be desirable; this metric does not declare every corrected intermediate discrepancy a harmful clinical event. It measures a possible blind spot of final-only scoring, not harm, causal propagation, or attention-detector superiority. This is a proposed scoped metric, not a verified first-ever methodological discovery.

On the authored engineering fixtures,5of15final-passing traces contain an earlier injected error. This tests the conditional denominator. **None of the80saved real-model outputs demonstrates such a final-passing error trace.** The numeric model lane and structured JSON metric are distinct formats; the saved numeric observations are not a MedHELM JSON-model evaluation.

## Actual attention comparison

The20fresh development outputs contain4incorrect and16correct trajectories. All three learned detectors were calibrated separately on the same46correct groups among60calibration outputs, with a5%nominal target (2/46calibration false alarms for each). Thresholds were frozen before development capture.

| Method | Errors caught | False alarms among correct cases |
|---|---:|---:|
| Attention routing |3/4|0/16|
| Hidden-state probe |0/4|2/16|
| Adapted Lookback |3/4|5/16|
| Operation guard |4/4|0/16|
| Exact source checker |4/4|0/16|
| Operation guard + attention |4/4|0/16|
| Exact source checker + attention |4/4|0/16|

Attention adds0catches and0earlier warnings beyond exact source verification here. Four errors and16negative groups do not establish population superiority or a reliably low false-alarm rate. Do not describe this as evidence that attention detects medication errors the strongest verifier misses.

The numeric task uses synthetic medication-calculation wording and arbitrary simulation units; it is not a patient workflow, clinical reasoning trial, or prescribing evaluation. The real error examples are model-generated calculation/instruction mistakes. The independently implemented arithmetic labeling contract is inspectable; no clinician adjudication is claimed.

## CPU verification without model downloads

Install NumPy, then run:

```sh
python verify_model_results.py
```

It verifies hashes for80saved answer records and their genuine exported risk arrays, reproduces all3calibration thresholds, checks20development trigger positions for routing/probe/Lookback/exact checking/hybrid, and checks reported counts. The exported risk arrays are unchanged subsets of original capture files. This recount does not re-extract attentions from base-model weights; original feature-member hashes are retained in `CAPTURE_INDEX.json`. `ATTENTION_REPORT.json` is the returned report, not a fresh result.

## Optional MedHELM integration

With MedHELM0.9.0 installed, run from this folder:

```sh
python -m unittest discover -s . -q
PYTHONPATH=. medhelm-run --plugins helm_trace_gap_run_specs \
 --run-entries synthetic_medication_handoff_trace_gap:model=simple/model1,model_deployment=simple/model1 \
 --suite trace_gap_smoke --max-eval-instances 5 \
 --output-path integration_output --local-path integration_service \
 --disable-cache --exit-on-error
```

Use fresh output directories for an independent rerun. `simple/model1` is a dummy framework backend. Its five responses were correctly classified as invalid structured handoffs; this tests integration, not medical-model performance. The optional metric is specified by `trace_gap_metric.FinalPassIntermediateFailureMetric`. The run spec appends it to the existing source-preservation metrics. It does not invoke the attention detector inside MedHELM; the genuine attention comparison is provided separately as a reproducible saved-results audit.

The metric and run-spec files are the only additional integration surface. The scenario/demo files are included to make the package standalone. Neither model weights nor a new training pipeline is required. No public PR, maintainer approval or adoption is implied.

## Next evidence needed

A genuine hidden-final-score example remains the open item. A small subsequent development workflow could take all20saved initial model traces through an independently prompted source-aware review/finalization stage. It would preserve every original mistake and measure whether model-generated recovery yields a correct final answer. This would be a new, explicitly labeled multi-call workflow, not a replacement for the existing detector result. Do not select only successful recoveries, inject a mistake, or relabel a trace to force the desired example. No such new model calls were made in preparing this release.
