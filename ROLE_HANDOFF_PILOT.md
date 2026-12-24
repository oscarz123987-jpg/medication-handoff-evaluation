# Condition C — role-changing, six-call medication information handoff

**Status: implemented for prospective testing, NOT run on real LLMs.** No MedHELM or HAIME upstream acceptance is implied. This experiment was specified after two independent synthetic structured handoff studies reported zero errors on GPT-4.1 and GPT-4.1-mini. Those zero-error results remain part of the record; Condition C is explicitly a new follow-up experiment.

## Research question

Can real language models preserve prescribed information when a fictional note containing current and historical medication records is extracted, normalized, reconciled, converted into text, reconstructed as JSON, then handed off a final time?

Every step is a *separate* API request with no conversation history. The first call alone sees the source note. All later calls receive **only the preceding response string**. The evaluation code retains the independently generated reference, which is never sent to calls 2–6. This benchmark tests transmission and transformation under restricted context, not real clinical reasoning or patient safety.

## Cases and stages

The default 50 fresh deterministic synthetic cases (seed `20261225`) have:
- 3–5 **current** records and 1–3 **historical** records;
- overlapping fictional drug names, unambiguous record identities, mixed g/mg/mcg doses, mg/mL concentrations, oral/enteral routes, and fixed frequencies;
- scripted ground-truth dose in mg and mL per dose calculated with `Decimal`.

Six calls:

1. **Extract** from note to JSON arrays `current` and `historical`.
2. **Normalize** current-record doses to mg and mL, preserving histories.
3. **Reconcile** groups and mark current versus historical without replacing current with old records.
4. **Text handoff**: transform all records to explicit, line-oriented textual field clauses, with no accompanying JSON.
5. **Reconstruct** JSON using only the text output from stage 4.
6. **Final handoff**: preserve the full reconstructed record without changing fields.

The fourth stage is a **constrained text format**, not unrestricted narrative prose. A separate deterministic parser scores it. This format restriction improves scoring reliability but limits ecological realism.

## Scoring safeguards

The scorer checks identity/group membership and all required fields of each emitted record against the hidden reference, including newly computed quantities where appropriate. It separately reports:
- newly observed discrepancies, persisting discrepancies, corrected fields;
- source correctness and correctness given the immediately preceding *model-produced* input (when that input is scorable);
- final correctness and final-passing trajectories containing an earlier recorded error;
- unscorable/invalid JSON or text outputs **separately from observed medication discrepancies**.

A correction in an authored fixture is not evidence of naturally generated model recovery. An unparseable response may indicate format noncompliance, but cannot be presumed to contain a particular factual medication mistake. Stage-level equality comparisons reveal observed transitions, not causal agency or clinical harm.

## Offline tests

```bash
python3 -m unittest test_role_handoff_pilot -v
```

The tests use manually modified responses only to verify the scorer's behavior, including error recovery and record-group confusions. They do not make paid model calls.

## Real-model experiment

Keep the prior two studies separate. With a **private** OpenAI key set locally, from repository root:

```bash
python3 role_handoff_pilot.py --cases 50 --seed 20261225 --model gpt-4.1-mini --model gpt-4.1 --out role_handoff_results.jsonl
```

This entails up to **600 paid model calls**: 50 cases × 6 calls × 2 models. A third model would add 300 calls. A completed case is saved to JSONL immediately, including all raw prompts and responses, model ID, reference values and trace-level scores. A network interruption does not erase completed cases; rerun identical arguments to resume. `role_handoff_results.summary.json` is created after the full run. Save the original JSONL file locally; never commit API credentials, patient data or personal records.

### Interpretation

Do not keep modifying prompts or selecting only failed examples to manufacture success. Report all cases, including any perfect runs, separately for each model and each experimental condition. If a discrepancy appears, verify it against raw prompts, the source note, expected values, and an independent check before reporting to MedHELM. This is a feasibility experiment for the proposed evaluation gap, not a clinically validated benchmark or a claim of natural recovery until actual results support it.

## Code

- [role_handoff_pilot.py](role_handoff_pilot.py): generator, six isolated calls, source-aware scorer and resumable experiment.
- [test_role_handoff_pilot.py](test_role_handoff_pilot.py): offline regression tests.
- [Condition A](MULTITURN_PILOT.md) and [Condition B](STRESS_PILOT.md): completed earlier study designs.

## Post-hoc diagnostic (added AFTER inspecting real-model outputs)

For GPT-4.1 `role-001`, stage 5 changed `id` to `record_id`; this violates the declared JSON schema and made both stages 5 and 6 unscorable. An exploratory **post-hoc** analysis now reports two separate questions: (a) strict schema contract compliance, which must remain as originally scored; (b) medication-field preservation if `record_id` is unambiguously interpreted as an identifier alias. This cannot be presented as a preregistered fix or a proven medication-information error.

To run **without any model calls** on saved data:

```bash
python3 -m unittest test_role_handoff_alias_audit -v
python3 role_handoff_alias_audit.py --input role_handoff_results.jsonl --out role_handoff_alias_audit.json
```

The audit never edits the source JSONL and includes its SHA-256, saved strict score verification, model/case breakdown, raw-output checksums, strict and alternative stage statuses, and the remaining factual discrepancies. Normalization is limited to stages 5/6 and refuses ambiguous `id`/`record_id` combinations or duplicate record IDs. Do not apply this alternative scoring retroactively as though it were the original benchmark specification. Report both versions and audit the original records when making research claims.
