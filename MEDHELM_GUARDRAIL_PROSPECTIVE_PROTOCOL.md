# Frozen prospective handoff reliability comparison — v1

**Protocol date:** December 25, 2026. **State:** preregistered in this repository before any new model outcomes. Code and tests are implemented; no paid calls made by GitHub. **Not clinically validated.**

## Why this is different

The previous 50-case experiment was **negative** for arithmetic-only early intervention: **26/50** usable-and-correct handoffs versus **28/50** with strong final-only source-aware correction. The follow-up forensic audit showed that 19/50 early and 20/50 final-only stage-5 outputs omitted record IDs. When source-field fingerprints were unique, middleware could reconstruct IDs from stage 4 without looking up the hidden reference. This retrospective repair does **not** establish a real improvement.

We will prospectively compare a **conservative all-stage integrity gate** (including ID recovery where uniquely traceable) against the earlier **strong source-aware final-only arithmetic repair**, on **50 newly generated** fictional medication tasks. The proposed guardrail cannot see the independent reference after stage 1. Its success requires six actual model calls; model abstentions count as failures.

## Frozen configuration

- Cohort: `make_cases(50, seed=20261226)`, IDs `role-000` through `role-049` (new compared with `20261225`). Do not select only failure cases.
- Model: `gpt-4o-mini`, temperature `0`, six original role-changing prompts, 50 cases × 2 independently generated arms, alternating arm order across case indices.
- **Control, final_only:** six model calls with original prompt, no intermediate corrections, then the established `safe_volume_patch` policy at stage 6 using source truth, with existing unambiguous alias normalization. Invalid final structure/identity is a failure.
- **Treatment, guarded:** stagewise field checking, deterministic arithmetic computed from prior accepted handoff, exact six-source-field match for missing stage-5/6 IDs, and one bounded retry at a rejected stage with its reason. Hidden truth is **never** sent to the guarded model or used by its middleware; it sees only the original note at stage 1 and accepted immediately prior output afterwards. A non-recoverable malformed output after retry causes an abort, counted as a failure.
- **Primary:** correctly scored **and** structurally scorable final out of all **50 attempted** cases (aborted = failure). Pair outcomes by case: both pass, both fail, guarded only, final-only only.
- **Secondary:** semantically wrong vs schema-unscorable vs aborted; retries; number of model calls; deterministic middleware repairs, first observed error and missing-identity cases; strict-schema result where eligible.
- **Cost:** control exactly 300 model calls; guarded between 300 and 600, maximum **900 calls** total across arms. **This is not equal model-call cost.** Any claim about improved reliability must report calls, retries, cost, and aborts, and not assert a matched-budget win. This is an initial *policy comparison*, not a causal test of retry timing in isolation.
- **Interpretation:** the policy and error mechanisms were designed after seeing earlier 50 cases; new cases are a fresh *execution cohort* but **not** a fully independent discovery/confirmation sample. Report all cases and keep the frozen previous results separately. No stopping early when favorable.
- **Security:** fictional records only, no real patients, private API key loaded from environment, never committed.
- **Reproducibility:** checkpoint each actual paid call (case/arm/stage/attempt, exact prompt hash, raw model response). A checkpoint from a changed study is refused; rerunning the same exact command reuses completed calls.
- **Model unavailability:** if unavailable, **stop and document it**; do not substitute a different model without a revised protocol.

## Commands

On the local Mac in the nested clone:

```bash
cd ~/medication-handoff-evaluation/medication-handoff-evaluation
git pull origin medhelm-multiturn-pilot
python3 -m unittest test_medhelm_guardrail_prospective -v
python3 medhelm_guardrail_prospective.py --plan-only
```

These commands make **zero model API calls**. Only after verifying the plan and accepting the maximum 900-call budget:

```bash
python3 medhelm_guardrail_prospective.py --execute \
  --out medhelm_guardrail_prospective.jsonl \
  --checkpoint medhelm_guardrail_prospective_checkpoints.jsonl \
  --timeout 300
```

Output will include `medhelm_guardrail_prospective.summary.json`. Do not upload credentials. Upload the summary *and* raw study file when available for independent verification.

**Research status statement:** This is a prospective evaluation of an already-designed guardrail, *not proof of higher accuracy*. Upstream MedHELM acceptance or integration into a clinical product is not claimed.
