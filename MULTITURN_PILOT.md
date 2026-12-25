# Multi-turn medication-information handoff pilot (proposed MedHELM contribution)

**Status:** Runnable standalone research implementation, **not yet run on real LLMs** and **not accepted or integrated by MedHELM**. The existing one-call MedHELM smoke test and authored fixtures remain separate. Do not interpret the unit tests as empirical evidence of naturally occurring model errors.

This prototype addresses Juan Martinez's two review requests: (1) measure real model-generated errors rather than manually authored errors; (2) test actual handoff across independent model calls with restricted visibility.

## Design

For each synthetic case, six successive **independent** LLM calls are made:

| Call | Input visible | Requested output |
|---|---|---|
| 1. Extract | The original fictional note | Structured prescription fields |
| 2. Convert | **Only call 1's raw output** | Retain fields; add dose in mg |
| 3. Volume | **Only call 2's raw output** | Retain fields; add mL per dose |
| 4. Daily | **Only call 3's raw output** | Retain fields; add mg and mL per day |
| 5. Weekly | **Only call 4's raw output** | Retain fields; add mg and mL per week |
| 6. Handoff | **Only call 5's raw output** | Return final full record, no new calculation |

The script sends no accumulated conversation history. It deliberately does **not** make source notes, earlier messages, reference answers or evaluator objects available to calls 2–6. The same model can generate each call, but each call has a fresh system prompt. The script tests *information persistence under restricted context*, not a multi-agent collaborative workflow.

### Sources and ground truth

Cases are deterministic with default seed `20261223`. Drug identifiers are deliberately fictional; units are arbitrary simulation quantities. A script samples drug labels, grams per dose, mg/mL concentration, route, and fixed administrations per day. Each note is formatted from this structured prescription with no extra source facts. Derived values use Python `Decimal`, not an LLM or manual labels:

- mg/dose = grams/dose × 1000
- mL/dose = mg/dose ÷ (mg/mL)
- mg/day and mL/day = per-dose amounts × fixed administrations/day
- weekly totals = daily totals × 7

No clinical dosing recommendations are made. This is not suitable for patient care.

### Error scoring

Each stage is checked against the **original hidden reference source**, which the scoring script retains but **never sends to downstream model calls**. The scorer records:

- Source-field preservation and cumulative stage correctness.
- New discrepancies, inherited discrepancies, and corrected fields, relative to the preceding emitted stage.
- Whether new calculations are correct **given the previous stage's actual output**. This helps distinguish inheritance from a newly introduced arithmetic error. When the preceding output cannot be parsed, the conditional score is undefined.
- Whether an earlier inconsistent record was later replaced with a correct final record (hidden by final-only scoring).

The main hidden-error rate uses `# final-passing traces with any earlier incorrect stage / # final-passing traces`; if there are no final-passing traces, it reports `null` rather than zero. A recovered discrepancy is not automatically a harmful clinical event.

Malformed responses are scored as invalid model outputs. **API failures are not silently scored as model errors**: the runner stops and can resume from successfully saved case/model pairs. The underlying JSONL retains complete model outputs, not just aggregate success counts.

## Run

Requires Python 3.10+ and an OpenAI-compatible chat-completions endpoint. No Python package installation is needed. Provide an appropriate API key and two or three model identifiers supported by that endpoint; the script does not supply a paid model or spend tokens without being invoked.

```bash
export OPENAI_API_KEY='YOUR_KEY'
python3 -m unittest test_multiturn_pilot -v
python3 multiturn_pilot.py \
  --cases 40 --seed 20261223 \
  --model YOUR_MODEL_ID_1 --model YOUR_MODEL_ID_2 \
  --base-url https://api.openai.com/v1 \
  --out pilot_results.jsonl
```

Choose actual model IDs; placeholders will not run. For local servers, set `--base-url` and `--key-env` accordingly. Some providers do not support temperature zero; use `--temperature` to configure. Record model versions, date, endpoint, seed, temperature and failures when reporting empirical results.

The runner writes:

- `pilot_results.jsonl`: per-case original source, note, six raw outputs, per-stage flags, configuration and model ID.
- `pilot_results.summary.json`: count-based aggregates, including stage failures, final failures, detected recoveries and final-pass intermediate-error rates.

A dataset fingerprint prevents accidentally mixing different synthetic seeds or case counts in the same output file. Repeating an invocation with the same arguments resumes completed pairs. **Do not share raw API keys or personal/clinical data.**

### Follow-up studies, not part of this initial implementation

Run **30–50 cases on 2–3 actual models** first. Report all observed outcomes, including zero errors. If the straightforward task is too easy, run a separate, clearly labeled stress-test with longer lists, mixed units, similar fictional names, more turns or distractors; do not cherry-pick successful failures. Check that task outputs make sense under the study contract and document any model parsing limitations.

Once there is actual real-model evidence, propose a MedHELM custom adapter/client following HealthAdminBench's multi-call pattern. No such adapter or client is claimed or implemented in this branch. Ask the maintainers before opening an upstream PR.

**For review:** `multiturn_pilot.py` implements generation, six-call execution and scoring; `test_multiturn_pilot.py` contains offline tests. Results require running actual model APIs.
