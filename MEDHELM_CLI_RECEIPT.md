# MedHELM six-call integration: executed framework receipts

**This is not MedHELM maintainer approval or an upstream integration.** It documents successful execution inside an actual, independently checked-out MedHELM framework using **synthetic fixture replay** in place of a paid or clinical model.

## Completed GitHub Actions runs (December 24, 2026)

- [Native MedHELM CLI run — success](https://github.com/oscarz123987-jpg/medication-handoff-evaluation/actions/runs/51690718871)
- [MedHELM real-class API smoke — success](https://github.com/oscarz123987-jpg/medication-handoff-evaluation/actions/runs/51690718798)
- [Offline handoff test suites — success](https://github.com/oscarz123987-jpg/medication-handoff-evaluation/actions/runs/51690718754)

The native CLI job checked out **PacificAI/medhelm** from its main branch, installed the actual framework, registered a local custom adapter and two local harness deployments, then invoked:

```bash
medhelm-run --plugins medhelm_live_handoff.run_specs \
  --run-entries 'medication_handoff_live:n_cases=1,seed=20261225,model=handoff/replay,model_deployment=handoff/replay' \
  --suite handoff-live-replay --local-path /tmp/medhelm-handoff-smoke \
  --max-eval-instances 1 --num-threads 1 --exit-on-error
```

The actual MedHELM runner logged **one outer request**, generated **24 statistics**, and wrote `run_spec.json`, `scenario.json`, `scenario_state.json`, `stats.json`, and `per_instance_stats.json` under `benchmark_output/runs/handoff-live-replay/`. No OpenAI API key or external inference was used in the replay run.

The companion real-class API smoke asserted that the custom Client made **six nested, sequential requests** with the immediately preceding raw response as its only model-visible user input after the first step, and that the final metric reported successful execution and strict correctness on a deterministic fictional reference. Earlier unit tests exercised the same isolation and API error handling using fake HELM objects.

## Important distinctions

**Technically confirmed:** The proposed Scenario / Adapter / Client / Metric / RunSpec wiring can execute in a real MedHELM checkout, and a full six-step generated-completion trace can be returned and scored.

**Not yet confirmed:** A live MedHELM model deployment through this harness, clinical relevance, naturally occurring hidden factual medication errors, improvement over existing benchmark metrics, contributor-review acceptance, or a merge into PacificAI/medhelm.

**Replayed data are authored ground-truth fixtures**, not model-generated output. Real GPT-4.1/mini Condition A/B experiments previously produced zero detectable medication-field errors. Condition C's partial real-model experiments showed schema drift and post-hoc format normalization, without confirmed medication-value loss.

## Upstream proposal

Ask the MedHELM maintainers whether an optional multistage handoff benchmark measuring *schema integrity versus factual preservation* would fill a useful gap. If they agree, submit a scoped upstream change (scenario, adapter, episode client, metric, run spec, model registry, tests) adapted to their code review standards. The current implementation lives only in the contributor's repository and relies on a local editable adapter-factory registration, as documented in [medhelm_live_handoff/README.md](medhelm_live_handoff/README.md).
