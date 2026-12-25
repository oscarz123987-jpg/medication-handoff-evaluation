# Stress pilot B: multiple medications, mixed units, ten isolated calls

**Status:** Code added for a new, separately specified experiment. No results from actual models are claimed here. The completed 40-case × 2-model single-medication baseline remains unchanged, with **0 detected intermediate or final errors** in its reported summary. Baseline A and stress pilot B must always be reported separately.

## Why run this

Juan Martinez of the MedHELM team requested evidence of natural LLM errors in actual multi-turn medication information handoffs. The simpler six-call baseline produced no errors in 80 model trajectories. This is a harder but still objectively scorable synthetic task, not a clinical evaluation or an injection of deliberately incorrect intermediate stages.

Each stress case contains **3–5 different fictional prescription records**, some with similar fictional names, shuffled order, mixed *g/mg/mcg* doses, concentration in mg/mL and fixed administrations per day. All source records and ground-truth arithmetic are created deterministically with Python `Decimal`. Original reference values are never included in downstream prompts.

Each case is handled by ten **separate** API calls. Stage 1 sees the synthetic note; each later stage sees **only the raw output of the immediately preceding call**, never the original note or earlier dialogue. Stage tasks:

1. Extract all prescriptions into a JSON array of medication records.
2. Normalize each dose to mg.
3. Derive mL per dose.
4. Derive mg per day.
5. Derive mL per day.
6. Derive mg per week.
7. Derive mL per week.
8. Sort records by unique prescription ID while preserving values.
9. Add medication count.
10. Return the complete final handoff unchanged.

Scoring preserves medication identity instead of checking aggregate numerical totals alone. It detects missing, duplicate, extra or swapped prescription IDs, wrong values in individual records, mistaken unit conversions, and errors at specific stages. It distinguishes **new discrepancies**, **inherited discrepancies**, **subsequent corrections** and **whether a new calculation is correct given the previous record received**. Final-only misses are counted when a final passing record had an incorrect earlier emitted record. An invalid input makes conditional arithmetic undefined, not automatically wrong.

## Run 40 fresh cases on two real models

Run from the branch directory with a private API key configured in your shell. **Do not paste API keys into the repository, upload private clinical data or reuse a baseline result file.**

```bash
python3 -m unittest test_stress_pilot -v

python3 stress_pilot.py \
  --cases 40 --seed 20261224 \
  --model gpt-4.1-mini --model gpt-4.1 \
  --out stress_pilot_results.jsonl
```

Requires `OPENAI_API_KEY` in the environment. This is **800 model calls** (40 × 10 × 2), which may incur API cost. The program writes every completed trajectory to JSONL and writes `stress_pilot_results.summary.json` after all requested model/case pairs complete. If an API call fails, rerun the exact command to resume; any incomplete *case* starts over, and no error is fabricated. The output records API endpoint, temperature, case seed fingerprint and model. An explicit output path is used to avoid mixing pilot B with baseline A.

### Research guardrails

- The task and 40-case seed were specified before observing stress-pilot model outcomes. Do not silently change the seed or task until favorable failures appear.
- Report all completed cases, model versions, failures, invalid JSON and stage-level output—not only the error-containing examples.
- The benchmark tests **fictional information preservation and arithmetic**, not real prescribing safety or patient benefit.
- Longer chains include some preservation-only steps, so a failure rate cannot by itself reveal which mechanism caused it.
- These synthetic values and medications are not validated prescriptions.
- A successful pilot supports discussion with MedHELM but does not itself constitute upstream integration. Juan requested actual LLM evidence before integration work.

## File index

- [stress_pilot.py](stress_pilot.py): generator, ten-call runner, automated scorer, incremental saved outputs.
- [test_stress_pilot.py](test_stress_pilot.py): offline unit tests for correct traces, identity swaps/duplicates, arithmetic and conditional checks, recovery, output errors and note isolation.
- [Original six-call pilot](MULTITURN_PILOT.md): baseline implementation, not replaced by this experiment.
