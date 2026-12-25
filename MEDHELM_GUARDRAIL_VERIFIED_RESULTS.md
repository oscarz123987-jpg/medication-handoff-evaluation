# Independent verification — prospective all-stage guardrail vs strong final-only baseline

**Date:** December 25, 2026. **Independent source:** Researcher's uploaded full 50-case result JSONL (`medhelm_guardrail_prospective.jsonl`), not merely its printed summary. **SHA-256:** `1caa96af0740e74d096c94f21031fd05819515aeac4b8604458293d1419572c1`. **Experiment ID:** `b5e34bc12b1b3de211d447680149f2106f4464975c3a5ef346dc1caa999ee4d8`. **New-case seed:** `20261226`. **Dataset fingerprint:** `2348e0da50300aec2fb9916b77fca01075bfb98666fd1028f1e7f462d0facc76`.

## Independently checked results

An independent Python/Decimal implementation re-read all 50 paired case objects, verified unique IDs, independently regenerated all 50 synthetic source references and notes with the locked seed (matching every saved reference and the exact dataset fingerprint), parsed each `final_after_policy`, and compared every expected source field, physical dose amount, `dose_mg`, `ml_per_dose`, and group/status against the regenerated reference. It treated missing or duplicated IDs as **unscorable**, not necessarily medication errors. All rederived case statuses agreed with the recorded classifications.

| Endpoint | Guarded | Final-only |
|---|---:|---:|
| **Correct and scorable / all 50 attempted cases** | **45/50 (90%)** | **39/50 (78%)** |
| Factually wrong completed final | 0 | 0 |
| Unscorable final | 0 | 11 |
| Aborted before final, scored as failure | 5 | 0 |
| Reported model requests represented in file | 298 | 300 |
| Recorded retry attempts | 10 | 0 |
| Rejected model outputs | 15 | 0 |

Paired outcomes: **35 both correct, 10 guarded-only, 4 final-only-only, 1 neither**. Observed absolute difference: **+12 percentage points** in the guarded arm. Two-sided exact McNemar/sign test on 14 discordant pairs: **p = 0.1795654**, so this study does **not** establish statistically conclusive superiority.

## What the middleware actually did

Exactly **85 deterministic repair events** among accepted guarded handoffs:

- **64 IDs** recovered at stage 5 by uniquely matching all six source-field attributes to a previously accepted stage-4 model-produced record.
- **15 `ml_per_dose` fields** recalculated at stage 2.
- **6 `dose_mg` fields** recalculated at stage 2.

A further **15 rejections** occurred, distinct from the 85 repair events. Ten were follow-on retries; five episodes were aborted after a second rejection. Observed aborted cases and reasons:

| Case | Stopped at | Recorded reason |
|---|---:|---|
| `role-001` | 2 | Unsupported structured record |
| `role-002` | 4 | Derived field changed for C01 |
| `role-009` | 4 | Current-group identity/record loss |
| `role-037` | 4 | Derived field changed for C03 |
| `role-038` | 4 | Derived field changed for C01 |

All **11 final-only unscorable finals** were independently found to lack an explicit ID; none of the final-only completed finals were independently demonstrably factually wrong under the source-aware semantic checker. For the guarded arm, all 45 accepted final outputs were factually correct under that checker.

Strict-schema scoring (different endpoint): guarded **43 strict-correct, 2 strict-wrong, 5 unscorable/aborted**; final-only **38 strict-correct, 1 strict-wrong, 11 unscorable**. Retain these numbers separately from semantic correctness.

## Credible inference and limitations

1. **Supported:** The implemented all-stage guarded policy yielded a higher *observed* correct-and-scorable completion rate on this new synthetic cohort, with fewer unscorable finals but five stopped executions. This result is reproduced by an independent semantic checker.
2. **Not established:** Generalizable causal or statistical superiority, clinical safety, or a win versus a **strong final-only checker with equally sophisticated deterministic ID recovery using previous stage outputs**. The current final-only arm repairs volumes but does **not** implement the new ID restoration policy; thus the experiment compares bundles of features rather than isolating timing.
3. **Cost caveat:** Guarded made 298 reported requests and final-only 300, largely because guarded episodes terminated prematurely. This cannot be interpreted as evidence of lower cost. Token-level billing, network retries/timeouts, and provider-request receipts are not in this uploaded JSONL.
4. **Integrity caveat:** The uploaded JSONL has per-attempt acceptance flags and SHA-256 hashes of returned text but not every original model-facing request or provider receipts. The independent audit verified saved output semantics and in-file attempt arithmetic, **not** external API provenance.
5. **Pre-registration caveat:** The case seed is new, but the guardrail design and discovered missing-ID mechanism came from previously inspected cases; call this a *prospectively executed follow-up on new synthetic cases*, not a fully independent external validation.
6. **Reproducibility:** Keep original outputs unchanged. The raw 50-case file and any private key remain outside GitHub; the SHA-256 identifies the source used for verification.

## Recommendation for MedHELM maintainer

Offer this as a candidate **synthetic multistage information-handoff benchmark plus guarded-middleware ablation**, showing both positive and negative results. Ask for independent technical pilot review and a stronger final-only ID-aware comparator before claiming intermediate monitoring is uniquely advantageous. Upstream MedHELM adoption is **not** yet approved.
