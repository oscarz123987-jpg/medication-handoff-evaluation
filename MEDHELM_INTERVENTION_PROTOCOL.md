# Exploratory paired intervention: stage-2 versus final-only correction

**Research status: protocol and implementation completed; no prospective corrective model calls have been run yet.** The historical 50 GPT-4o-mini traces have been inspected, so this is an **exploratory follow-up**, not an independent held-out confirmation. The original negative GPT-4.1/mini and mixed GPT-4o-mini outcomes remain unchanged.

## Why this experiment

The existing 50-case study independently verified 18 trajectories containing genuine incorrectly calculated `ml_per_dose` values (30 affected fields), carried through at least stages 3–4. Ten final factual errors were identifiable; eight other early-error cases had unscorable final identities. A strong final-only validator still flags the identity failures. Therefore early checking showed **four-boundary fault localization**, but not additional *binary failure detection* over strong final-only checking or a real-world outcome improvement.

This study asks **whether applying the SAME deterministic source-aware volume correction earlier rather than later improves the proportion of final handoffs that are both semantically correct and scorable**.

## Locked design and cohorts

- **Exactly 50** original, complete `gpt-4o-mini` Condition C cases, with the same source notes, independent source records and stage-1/2 raw outputs.
- **File SHA-256 must equal** `6e653a31e813389defe9fa08cba3358822860cde05cc2523e89bca01bf8a8d2a`. The runner refuses all other files. No selection of only the erroneous cases.
- Stage 2 is converted to an identically serialized JSON object **for both arms**. No new model inference at stages 1 and 2.
- **Early arm:** one deterministic source-aware intervention immediately after stage 2. The checker changes *only* an incorrect `ml_per_dose`, when complete source fields, unambiguous record identity and derived `dose_mg` all match the source. It cannot fix other discrepancies, missing identities, or unfamiliar JSON. Then execute **four fresh model calls** (stages 3–6) with only previous raw output passed forward.
- **Final-only arm:** unchanged stage-2 information, same four new independent model calls (stages 3–6), then the **same deterministic arithmetic correction** at the final boundary. This control can also canonicalize the narrowly documented *unambiguous* post-hoc `record_id` and group-key aliases before a final arithmetic check. This intentionally gives a strong final-only comparator, not an artificially weak one. An ambiguous identity remains unscorable.
- The order of executing early/final arms alternates deterministically across the full cohort. Temperature `0`, model `gpt-4o-mini`. No LLM-as-judge or intervention prompt with leaked truth.
- Both policies have **one deterministic correction pass**, **four new model calls**, and the same source-visible verifier, but correction occurs at different pipeline boundaries. No additional model call is used *for* the repair operation. Costs of in-line checking and differences in elapsed latency are not measured here.
- **Up to 400 paid requests** total: 50 cases × two arms × four calls. Every call is checkpointed with a case/arm/stage and input SHA-256; interrupted runs resume without paying for completed requests. There is no cross-arm response reuse.
- `medhelm_intervention_results.jsonl` records all case/arm outputs, including failures; `medhelm_intervention_checkpoints.jsonl` stores stage-level resumes. Neither file is committed to GitHub.

## Outcomes and denominators

**Primary endpoint:** difference in **scorable AND factually correct stage-6 handoffs out of 50**, with **unscorable outcomes counted as failure**, compared by paired case. Report early-only wins, final-only wins, both wins and neither wins. A positive difference does not by itself imply clinical benefit.

**Secondary:** strict-schema final correctness, factual wrong vs structurally unscorable final breakdown, repaired-stage-2 case count, field count, potentially spoiled previously correct cases, and stagewise new error/onset histories. Primary and secondary numerical conclusions cannot be asserted until the actual model calls are performed.

**Reporting:** All 50 cases, including those with no source-discrepant stage-2 calculations, count in the denominator. Paired cases are not independent arms. A future prospective study on **new** cases would be required to confirm any benefit found here. The original GPT-4o-mini baseline is not itself a randomized matched-budget final-only repair trial; do not substitute its historical 10/50 final-failure count for the new comparator.

**Key controls and limitations:** Final-only can flag both schema failures and factual errors when scorable. This experiment tests *timing of deterministic arithmetic repair*, not whether learned monitoring detects mistakes better than direct checking. No clinical outcomes, patient data, MedHELM upstream adoption or reviewer approval.

## Run — first preflight WITHOUT a key or API charge

In your original nested checkout:

```bash
cd ~/medication-handoff-evaluation/medication-handoff-evaluation
git pull origin medhelm-multiturn-pilot
python3 -m unittest test_medhelm_intervention_comparison -v
python3 medhelm_intervention_comparison.py \
  --input role_handoff_gpt4o_mini_followup.jsonl --plan-only
```

Preflight verifies the exact frozen file SHA-256, all case IDs, original notes and source records, and counts patch eligibility in each arm. It incurs **zero model calls**, requires no API key and does not modify raw traces.

## Run only if the proposed 400-call budget is acceptable

```bash
python3 medhelm_intervention_comparison.py \
  --input role_handoff_gpt4o_mini_followup.jsonl \
  --out medhelm_intervention_results.jsonl \
  --checkpoint medhelm_intervention_checkpoints.jsonl
```

Use your existing private `OPENAI_API_KEY` environment variable; **never paste it into ChatGPT, terminal transcripts, GitHub, or source code**. No script here initiates paid inference automatically. Repeating the same command resumes from already completed checkpoints. If your account cannot call the fixed model, stop and report unavailability rather than silently substituting a model.

The implementation is standalone, compatible with the MedHELM-oriented synthetic handoff task, but **these repair policies have not been wired into the official MedHELM CLI harness**. The previously demonstrated MedHELM CLI integration was a fixture-replay benchmark, not this intervention study.

[Runner](medhelm_intervention_comparison.py) · [No-network tests](test_medhelm_intervention_comparison.py)
