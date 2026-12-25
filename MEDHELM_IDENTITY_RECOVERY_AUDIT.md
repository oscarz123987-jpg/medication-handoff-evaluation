# Forensic finding: deterministic recovery of omitted record IDs

**Status:** Observed raw GPT-4o-mini experiment results examined, with a **post-hoc middleware reconstruction sensitivity analysis**. The original 400-call measured outcomes remain **26/50 early** and **28/50 final-only**. The alternative counts below **are not** real-model outcomes or a valid replacement for the frozen trial.

## Exact data

- Original 50-case source run SHA-256: `6e653a31e813389defe9fa08cba3358822860cde05cc2523e89bca01bf8a8d2a`.
- Completed 400-call paired run SHA-256: `8b7967fbff8edddc4511e99902b9816a34dd1a822b238b1fbada68c8b4b23c3c`.
- All 50 cases, both policies, raw model stage outputs; no new inference calls.

## What actually happened

All **50/50 stage-5 outputs in each arm were parseable as JSON** (after removing ordinary outer markdown fences). The stage-5 structural failures were *not* caused by invalid JSON syntax.

- Early arm: **19 cases**, totaling **107 stage-5 records**, omitted their IDs.
- Final-only arm: **20 cases**, totaling **112 stage-5 records**, omitted their IDs.
- In the saved outputs, all 219 omitted stage-5 identities were recoverable **without the independent source reference** by requiring a unique exact-match of all six original source attributes (drug, dose value, unit, concentration, route, frequency) against the immediately preceding stage-4 model-produced labeled text, matching current/historical group and record counts. No fingerprint collisions were found in these observed cases. This is a post-hoc diagnostic, not a general guarantee.
- Stage 4 also omitted some required calculated fields in model-produced text: **14 current-record lines across six early-arm cases**, and **six lines across two final-arm cases**, according to a direct text inspection. Missing derived values are *not* silently restored by the identity matcher.

## What-if sensitivity: adding ONLY uniquely verified missing IDs to existing outputs

We performed an offline field-by-field source evaluation with physical dose equivalence (e.g. 0.025 g == 25 mg) after **only** populating omitted IDs from unique, exact source-field fingerprints of the prior stage-4 *model* text. The final-only arm used its recorded `after_policy_final` output, preserving its original arithmetic correction operation; no derived numerical fields were changed in this analysis.

| Endpoint | Early | Final-only |
|---|---:|---:|
| **Original measured correct + scorable** | **26/50** | **28/50** |
| **Post-hoc ID-restored correct + scorable** | **43/50** | **39/50** |
| Still factually wrong after ID restoration | 7 | 11 |
| Missing-ID stage-5 cases mechanically recoverable from prior model text | 19 | 20 |

Post-hoc paired source-aware outcomes after reconstructed IDs: **35 both correct**, **eight early-only**, **four final-only**, **three neither**.

**Interpretation:** Missing model-generated ID keys were masking a large amount of attributable medication information. A provenance-preserving middleware can reconstruct an absent key when (and ONLY when) the immediately prior accepted output contains a unique exact record fingerprint. This may improve the amount of usable structured information **without asking a model to regenerate the missing record IDs**, but the exact future stage-6 output after changing stage 5 is unknown.

**Not an empirical win:** These numbers modify saved outputs after the experiment and do not represent a new prospective controlled policy. We cannot replace the published original endpoints with 43/50 or 39/50, nor claim significance or clinical benefit. There is no evidence of a valid held-out gain until a fresh comparison with all attempted cases and retry costs is completed.

## Mechanical code fix

[medhelm_identity_recovery.py](medhelm_identity_recovery.py) implements unique exact matching to previously accepted stage fields, rejects duplicate fingerprints, missing/extra records, id conflicts, changed source fields and invalid numeric signatures, and logs every middleware-supplied ID. The [stagewise integrity gate](medhelm_handoff_guardrail.py) uses this at stages 5 and 6, **not** at the original stage-1 extraction or to infer source truth. The separate [MedHELM guarded client](medhelm_live_handoff/guarded_client.py) still retries malformed cases it cannot safely recover.

The policy does not claim that the model produced the repaired ID, and corrected stage-5 output is passed as the visible input to stage 6 only when a real future run uses the guarded policy. All tests are offline fixtures and cannot substitute for new actual model calls.

## Remaining failure categories

- Some model stage-4 labeled lines omit derived quantities entirely, notably in `role-020`, `role-023` and `role-027` for the early arm. Stagewise field integrity checks must reject or regenerate these missing field lines rather than silently score them as correct.
- Some stage-5/final records contain actual wrong calculations even with repaired IDs. Identity recovery cannot fix factual arithmetic errors.
- An initial stage-1 incorrect source extraction remains an unsolved error mode without separate source-aware evaluation.

**Next evidence gate:** execute a new **prospectively frozen** cohort with an unchanged model and fair final-only baseline, report the percentage correct **and** scorable among all attempted cases plus aborts, retries and model calls. Do not optimize on this 50-case reused cohort then call it held out.
