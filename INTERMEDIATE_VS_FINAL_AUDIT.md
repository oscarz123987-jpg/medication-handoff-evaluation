# Retrospective intermediate-versus-final checking: GPT-4o-mini Condition C

**Date:** December 24, 2026. **Design:** 50 previously captured synthetic administrative medication-information trajectories; six independently executed model stages per case; no further model inference. **Original source JSONL SHA-256:** `6e653a31e813389defe9fa08cba3358822860cde05cc2523e89bca01bf8a8d2a`. **Status:** Post-hoc observation; no prospective intervention or clinical validation.

## Independently verified descriptive outcomes

The saved source records and model outputs were reviewed using a separate Decimal-based semantic comparator, with explicit record identities required. Physical equivalences such as 0.025 g = 25 mg do **not** count as medication-quantity errors.

| Outcome | Cases out of 50 | Interpretation |
|---|---:|---|
| Factual volume-calculation error verified at intermediate stage 2 | **18** | 30 wrong volumes; 29 were 1,000× and one was 2× wrong |
| Same errors remain verifiable at stages 3 and 4 | **18** | Direct evidence of downstream persistence |
| Factual errors independently verifiable at final stage 6 | **10** | Final-only arithmetic checking can detect these |
| Stage-6 schema/identity failure | **21** | Final-only checking can detect the failure, but **cannot reliably attribute per-record medication facts** |
| Both an earlier factual volume error **and** unscorable final identity | **8** | Early checking adds factual localization despite a later general schema-failure flag |
| Factual errors spontaneously corrected by stage 4 | **0** | No evidence that final-only checking misses a naturally corrected case |
| Final response factually correct, with identifiable records | **19** | Conditional on valid identity mapping |

The 18 cases with early factual errors split into **10 with a verifiable incorrect final handoff** and **8 with a final output too ambiguous to score per record**. In the 10 final-verifiable cases, intermediate checking can identify the wrong calculated field at **stage 2 instead of stage 6**, four handoff boundaries earlier. In the other eight, the early check provides an attributable arithmetic error that cannot be reconstructed confidently from the final output alone. The final-only checker nevertheless **detects a structural failure** in all eight, so they must not be counted as extra binary failures found only by intermediate monitoring.

**Ten final factual-error IDs:** `role-002, role-006, role-008, role-009, role-020, role-021, role-023, role-027, role-042, role-049`.

**Eight early factual-error IDs with an unscorable final:** `role-007, role-010, role-011, role-013, role-029, role-030, role-032, role-034`.

## Detection comparison, with honest denominators

**Final-only source-aware checker:** identifies 10 *attributable factual* failures; separately flags 21 identity/schema failures. Thus it generates **31/50 total failure warnings**. Importantly, 21 warnings are opaque schema issues, *not* proof of specific medication field changes or preservation.

**Intermediate source-aware checker:** identifies 18 cases with attributable incorrect fields at stage 2; all 18 remain incorrect at stages 3 and 4. Of those, 10 are ultimately confirmed wrong at the final stage and 8 have an unscorable final stage. No additional binary failure detection over the final-only checker has been demonstrated, because all 18 trajectories already have either a wrong final value or a final schema failure.

**What intermediate checking adds:** earlier and more specific **field-level fault localization**: 18 exact wrong-volume cases at normalization, including eight for which the final output cannot be reliably matched to source identities. This can be actionable in a monitored workflow, but has not yet been shown to improve final outputs.

**What it does not show:** superior binary failure coverage, improved net corrections, naturally recovered factual errors, a hidden-error detection advantage over strong final verification, or clinical relevance. The source-aware arithmetic verifier is the appropriate baseline; comparing only with a weak final-checker configuration would overstate value.

## Mechanistic example

In `role-002`, current synthetic record `C05` specifies 125 mcg (= 0.125 mg) at 25 mg/mL: expected volume **0.005 mL**, actual model-produced **5 mL**. It appears in normalization at stage 2, remains in stages 3 and 4, and is still incorrect in the final stage. A full final verifier can catch it, but a stage-2 checker identifies the onset four stages earlier.

## Reproducibility

After pulling branch `medhelm-multiturn-pilot`, run the comparison entirely offline against the **original** local model-result JSONL:

```bash
python3 -m unittest test_handoff_detection_comparison -v
python3 handoff_detection_comparison.py \
  --input role_handoff_gpt4o_mini_followup.jsonl \
  --out handoff_detection_comparison.json
```

The program uses Decimal source arithmetic, recognizes only narrowly specified post-hoc format aliases at stages 5/6, and keeps all structural failures explicitly unscorable. It does not edit the frozen original scorer or source traces. The generated per-case report includes stages of onset, error fields, final status and exact lead time, plus the original file checksum.

**Interpretation for Juan:** The empirical requirement that errors *appear* and persist is supported on a genuine 50-case weaker-model run. The incremental value of monitoring every intermediate handoff is **fault localization and timing**, not yet improved binary detection over complete final source-aware validation. A prospective matched-budget intervention study would be necessary to claim improved final correctness. This contribution has **not** been accepted into official MedHELM.
