# Experimental trace-lineage evaluator for HAIME-style jobs

**Status: standalone prototype only.** Not submitted to, merged into, deployed on, or endorsed by Microsoft / HAIME. This provides a compatible *offline job envelope*, not a functioning Azure Function integration or Arena UI feature.

## Gap examined in the public HAIME repository

Reviewed December 2026:
- [HAIME evaluation engine](https://github.com/microsoft/healthcare-ai-model-evaluator/blob/main/docs/evaluation_engine.md) implements final exact match, summarization overlap, and TBFact factual consistency.
- [Custom evaluation add-ons](https://github.com/microsoft/healthcare-ai-model-evaluator/blob/main/docs/custom_evaluation_addons.md) permit specialized evaluators accepting a `model_run` job and writing `evaluatorresults`.
- No explicit, reusable **record-identity-aware field-error transition history across emitted multistage outputs** was identified in the inspected public metric modules. This is a *gap hypothesis*, not proof of uniqueness in all research or Microsoft systems.

## Contribution under test

A deterministic evaluator for already-recorded structured stage outputs. For every stage, it records:
- Reference-based correctness for each stable record ID and each field available at that stage.
- First observed discrepancy, discrepancy that appears after a previously correct observation, persistence across consecutive stages, and correction events.
- The stage of the first observed discrepancy and the stage where it was corrected.
- Final exact match, mean per-stage pass rate, invalid-stage rate, and the final-pass/earlier-failure conditional metric.

**A first-observed discrepancy is not a causal finding.** It may be an incorrect interpretation, inherited from external inputs not modeled, or a genuine model mistake. If an output is invalid, attribution stops at that stage rather than fabricating a lineage.

In a fixture with two wrong fields and a fixture with one wrong field at the same stage, final-only and stage-pass/fail vectors are identical; field-lineage output distinguishes them. That is a feature demonstration, **not evidence that HAIME users need it or that it improves outcomes**.

## Reproducibility

All tests are offline and make no API calls:

```bash
python3 -m unittest test_haime_trace_addon -v
```

To rescore previously saved stress-pilot traces **without requesting model inference**:

```bash
python3 -m haime_trace_addon.adapter --stress-jsonl stress_pilot_results.jsonl --out haime_lineage_audit.json
```

Run from the repository root. This script converts the existing stress-pilot's `source`, `reference`, and 10 emitted JSON strings into a constrained HAIME-style evaluation job. The input file is local and is **not committed to GitHub**. A zero-error rescore confirms agreement on this dataset but is not evidence of a failure mode.

For general use, the proposed HAIME-style `model_run` shape is:

```json
{
  "model_run": {
    "dataset": {
      "instances": [{
        "id": "synthetic-1",
        "references": [{
          "output": {
            "records": [{"id": "RX01", "drug": "Fictional-A", "dose_mg": "500"}],
            "fields_by_stage": [["drug"], ["drug", "dose_mg"]],
            "numeric_fields": ["dose_mg"]
          }
        }]
      }]
    },
    "results": [{
      "completions": {
        "text": "{\"stages\":[{\"stage_id\":\"extract\",\"records\":[{\"id\":\"RX01\",\"drug\":\"Fictional-A\"}]},{\"stage_id\":\"convert\",\"records\":[{\"id\":\"RX01\",\"drug\":\"Fictional-A\",\"dose_mg\":\"500\"}]}]}"
      }
    }]
  }
}
```

The optional `fields_by_stage` lists determine when derived fields first become required. They must grow monotonically and ultimately cover the reference schema. Explicit `numeric_fields` permit numeric-equivalent comparison of strings like `500` and numbers like `500.0`; categorical fields use strict string comparison. IDs are unique nonempty strings. The evaluator rejects malformed reference schemas or misaligned instances/results, and emits a per-instance error instead of inserting unverified labels.

The response includes `results[i].metrics` and `results[i].details.stages` plus summary counts and explicit denominators.

## Controlled comparison against simpler scoring

Run `python3 -m haime_trace_addon.comparison --out haime_trace_addon/CONTROLLED_COMPARISON.json` from the repository root. This is a **12-scenario scripted engineering demonstration**, not naturally produced model-output evidence. Each scenario has an independent edit-script oracle, including transient mistakes, persistent discrepancies, multiple affected fields, recurrent errors, and final-only mistakes.

The report juxtaposes (1) final-record exact match, (2) binary stage-level pass/fail vectors, (3) an **independently coded full field-by-field transition baseline**, and (4) our reusable lineage-report interface. Importantly, the full fieldwise baseline can recover **the same** first-observed-error and correction events as the proposed evaluator. Consequently, this study **does not claim an algorithmic advantage over complete field-by-field checking**. Its intended value is packaging, typed event reporting, consistent field identity, explicit denominators and missing-data handling in an evaluator interface. That usefulness requires independent user testing.

The comparisons with final-only and binary-stage metrics demonstrate information omitted by those **summary formats**, not information inaccessible to a user of HAIME's existing extensible infrastructure. The actual HAIME TBFact system was **not run** in this comparison, so do not describe the demonstration as an empirical win against TBFact, Microsoft model-as-judge tools, or other registered add-ons.

[Comparison implementation](comparison.py) · [Independent oracle regression tests](../test_haime_comparison.py)

## What it does not yet do

- It does not generate traces or integrate with HAIME/Azure blob storage/Arena. An actual add-on would need a Function App wrapper, packaging, deployment and team approval.
- It does not handle medical natural-language fact extraction, free-form text identity resolution, or clinical adjudication.
- It does not score sequence order or top-level metadata such as `medication_count`; the existing stress-pilot scorer remains responsible for those checks.
- It reports field-level correctness transitions, **not causal error provenance** and not clinically meaningful outcomes by default.
- It does not by itself show improved real-world detection, accuracy, or decision support. In the user-reported GPT-4.1 / GPT-4.1-mini single- and multi-medication tests, zero errors were detected across 160 trajectories. Raw records should be audited before publication claims.
- It is not a new model, attention monitor, patient risk predictor, or clinical decision system.

## What to ask Microsoft

1. Does HAIME already have a field-lineage evaluator outside the inspected public modules?
2. Is stable-identity, reference-based multistage error history a desirable distinct capability beyond TBFact and current custom evaluators?
3. Would an offline scorer wrapped as an Azure Function **evaluator add-on** fit HAIME's accepted contribution surface?
4. Which real team-selected workflow (or externally generated synthetic agent traces) would show whether the output helps identify repair points beyond ordinary stagewise checks?

Only after confirming that fit should this be adapted into a Microsoft-facing upstream PR. Their [contributor guidelines](https://github.com/microsoft/healthcare-ai-model-evaluator/blob/main/CONTRIBUTING.md) recommend proposing larger features to the team in advance.
