# Response to the negative 400-call intervention experiment: reliability design v2

**Status:** Guardrail implementation and deterministic offline tests completed. **No new real-model efficacy result** for this policy. The negative 26/50 versus 28/50 intervention comparison is frozen, unchanged, and must be disclosed.

## Mechanistic diagnosis from the aggregate results

The earlier policy changed **only** `ml_per_dose` immediately after stage 2, then left four subsequent outputs completely unconstrained. That makes a corrected number vulnerable to being altered or dropped downstream and leaves structural/identity failure untreated.

On the completed paired run, the early arm was **26/50** factually correct *and* scorable; the final-only arm was **28/50**. Exactly one case favored early; three favored final-only. **This is a negative result for the early arithmetic-only hypothesis**, not a reason to rewrite the scoring.

There is no evidence yet that any different policy improves the same endpoint. We do not know the four discordant pairs' precise failure mechanisms from the aggregate summary alone. The purpose of the audit script is to identify them from saved raw outputs.

## New policy: protect the integrity of every accepted handoff, not just one number

[Online gate](medhelm_handoff_guardrail.py) / [MedHELM AutoClient candidate](medhelm_live_handoff/guarded_client.py) / [offline tests](test_medhelm_handoff_guardrail.py)

1. Establish the chain of structured source fields from the **model's stage-1 extraction**. This is *not* a claim that the extraction is faithful to the original note. Ground truth is **not** sent to any downstream model.
2. After stage 2, independently recompute both `dose_mg` and `ml_per_dose` using **only fields in the accepted previous handoff**. If those derived fields differ, replace the model's incorrect calculation before stage 3. Record every correction.
3. At stages 3–6, verify **all source facts, identities, current/historical grouping, derived quantities and status** survived intact. Stage 4 must remain labeled text; parse the text but do not pretend it is JSON.
4. Normalize only documented unambiguous schema aliases at reconstruction/final stages; never guess missing/duplicate IDs, substitute a historical record, or invent a medication.
5. If a model response breaks an identity/field/contract rule, **reject it before passing it to the next model**. The candidate MedHELM client allows **one bounded regeneration attempt per rejected stage**, with feedback about the structural problem but **no ground-truth values**.
6. If the retry also fails, mark the entire episode as an **execution failure**, retaining partial outputs and rejection information. Never silently substitute a corrected answer or label it successful.

This changes the thing we control: **an accepted stage cannot silently lose an already observed factual field**. It can still fail because the original extraction was wrong, the accepted data were invalid, or the model repeatedly violates the schema. That is a reliability engineering property, **not evidence of higher measured end-to-end success**.

## The baseline cannot be artificially weakened

A comparison must include a final-only source-aware verifier that detects both malformed final schemas and wrong medication values when attributable. For fairness, report *all* of these separately:

- **Usable and correct** end-to-end output (primary; invalid/aborted = failure).
- Usable but factually incorrect output.
- Rejected/aborted episodes and number of model retries.
- Observed field-preservation violations caught before downstream forwarding.
- Model calls and costs, since the guarded policy can make up to **12 calls** vs an unguarded six.

Higher conditional accuracy among survivors is not a win if the gate rejects most cases. A guard can trivially achieve 100% conditional precision by rejecting everything. The primary metric must include all attempted cases.

**Do not use the original 50 inspected cases as held-out confirmation.** Any future real-model evaluation needs new synthetic cases with a new frozen seed and preregistered primary denominator. A fair comparator should be prospectively run on the *same* new cases, same model/deployment/temperature, with comparable retry or cost budgets. No cherry-picking or continuing until a favorable result appears.

## Immediate no-cost diagnostic: explain the existing four discordances

The saved 400-call results are on the researcher's computer. The summarized numbers alone cannot determine whether the four paired differences reflect schema drift, factual corruption, or regeneration variability.

```bash
cd ~/medication-handoff-evaluation/medication-handoff-evaluation
git pull origin medhelm-multiturn-pilot
python3 -m unittest test_medhelm_handoff_guardrail test_medhelm_guarded_client -v
python3 medhelm_intervention_forensics.py \
  --source role_handoff_gpt4o_mini_followup.jsonl \
  --intervention medhelm_intervention_results.jsonl \
  --out medhelm_intervention_forensics.json
```

This is **offline**, costs **$0**, does **not** alter source files, and emits first-error, first-unscorable-stage and guard-replay diagnostic counts, plus case-specific events for the paired discordant examples. It explicitly stops guard replay at the first intervention; downstream saved raw completions were generated without that intervention and cannot be reused as a counterfactual result.

## MedHELM implementation and integration boundaries

The guarded harness is **opt-in** and uses the existing MedHELM `AutoClient` interface:

```bash
python3 -m medhelm_live_handoff.prepare_cli_smoke \
  --medhelm-root "$MEDHELM_ROOT" \
  --config-root /tmp/medhelm-guarded-smoke \
  --guarded
```

The harness deployment entry in this **separate scratch config** points to `medhelm_live_handoff.guarded_client.MedicationHandoffGuardedClient`, rather than changing the frozen historical evaluation or upstream software. `medhelm_live_handoff.run_specs` and the scenario remain experimental; any results must identify the guard policy explicitly. Do not present an untested config as a real-model MedHELM result. The CLI smoke only verifies packaging/registry behavior with synthetic replay unless model calls are explicitly configured and paid for.

**Research conclusion now:** Field-lineage monitoring and localized errors are supported; arithmetic-only early intervention failed to beat final-only correction; the v2 integrity gate is a targeted, falsifiable attempt to address a different failure mechanism. Its improvement is not established until fresh paired inference is performed.
