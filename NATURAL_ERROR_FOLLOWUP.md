# Frozen follow-up to MedHELM request for naturally generated medication-information errors

**Status (December 24, 2026):** Experimental plan and independent auditing code are committed. **No GPT-4o-mini results have been run or claimed here.**

## Why this follow-up is necessary

MedHELM maintainer Juan Martinez requested evidence that real LLMs make errors in genuine multistep medication-information handoffs. Our 40-case six-call and 40-case ten-call structured tasks produced zero detected field errors for GPT-4.1 and GPT-4.1-mini. A 50-case role-based task (Condition C) found frequent schema drift, but the completed model outputs examined to date have not demonstrated medication-value corruption or naturally corrected field mistakes.

Rather than making more edits to already-observed prompts, this follow-up holds **the existing Condition C dataset and exact six stage prompts fixed** and tests a different, lower-cost model, GPT-4o-mini, on all 50 cases. We do **not** select cases because they are likely to fail, alter outputs, inject errors, or conceal previous negative results.

### Primary experiment

- **Cases:** All 50 deterministic Condition C cases from `make_cases(n=50,seed=20261225)`.
- **Model:** `gpt-4o-mini` (full model identifier as reported by your API endpoint); historical GPT-4.1/mini results remain separate.
- **Calls:** 50 × six independent stage calls = up to **300 paid inference requests**.
- **Temperature:** 0; other prompts and scoring unchanged.
- **Predeclared primary outcome:** number of complete trajectories containing a source-inconsistent *scorable* medication field, with per-stage counts and exact raw records.
- **Additional outcomes:** cases with naturally observed field corrections, final-passing cases with earlier field errors, unscorable outputs, strict-schema errors, API failures, and their denominators.
- **Exploratory alternative:** output-content audit recognizing only explicitly identifiable `record_id` and `current_medications`/`historical_medications` variants or two labeled arrays. Because these variants were studied after observing the earlier GPT-4.1 traces, this is **post-hoc** relative to Condition C; both strict and content-aware scores must always be reported.
- **Verification:** for every proposed error, inspect the original note, all six raw outputs, expected reference, and both scorers. Report all 50 cases, including zero-failure outcomes.

Official OpenAI documentation indicated GPT-4o-mini support through January 14, 2027, whereas GPT-4.1 nano had been retired in October 2026. If GPT-4o-mini is unavailable in the account, stop and document that; **do not quietly replace it with another model or retry only selected failed cases**.

## Run, keeping existing model results untouched

From your existing checked-out `medhelm-multiturn-pilot` repository, with your private `OPENAI_API_KEY` configured:

```bash
git pull origin medhelm-multiturn-pilot
python3 -m unittest test_role_handoff_content_audit -v
python3 role_handoff_pilot.py --cases 50 --seed 20261225 --model gpt-4o-mini --timeout 300 --out role_handoff_gpt4o_mini_followup.jsonl
```

Run only after checking billing limits; the script makes paid requests and saves completed cases, allowing an identical rerun to resume after interruptions. It creates `role_handoff_gpt4o_mini_followup.summary.json` when all 50 cases finish.

Audit the saved trajectories offline, making **zero new model calls**:

```bash
python3 role_handoff_content_audit.py --input role_handoff_gpt4o_mini_followup.jsonl --out role_handoff_gpt4o_mini_content_audit.json
```

For the previous partial GPT-4.1 / GPT-4.1-mini Condition C study, the same audit can be run separately using `--input role_handoff_results.jsonl --out role_handoff_content_audit.json`. This does not modify or improve the recorded strict scores.

## What would meet Juan's request?

At least one independently verified, *naturally model-generated*, source-inconsistent medication field in a complete six-call trace would provide initial evidence the benchmark captures a real error mode. Several cases or multiple models would be stronger. An intermediate mistake that later becomes correct would specifically support the final-only-hidden-error motivation, but must be observed rather than injected.

A schema key change alone is not a verified factual medication error. If this entire study again shows none, report the negative result and ask Juan whether the documented schema-consistency finding warrants a narrower benchmark proposal. Do not continue changing cases after seeing results just to get favorable failures.

**This research is synthetic, nonclinical, and not an evaluation of patient medication safety.** No MedHELM upstream integration or pilot acceptance is implied.
