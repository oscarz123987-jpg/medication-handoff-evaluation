# MedHELM six-call handoff integration candidate

**Status: implemented as a candidate package, NOT verified as an end-to-end MedHELM run, submitted upstream, or accepted by MedHELM.** The Python source is based on the current public HealthAdminBench client/adapter design. The MedHELM team must decide whether this contribution belongs in its benchmark suite. The original one-call `medhelm_plugin.py` remains distinct and should not be described as this integration.

## What was missing

The earlier scenario made one model call that wrote all three outputs at once. Juan requested *actual independent LLM requests*, with the entire record passed from one stage to the next and the original note hidden after extraction. This package now proposes the missing architecture:

1. `scenario.py` generates note + independently calculated synthetic reference; reference remains only in `Instance.extra_data`.
2. `adapter.py` produces **one** outer MedHELM Request, routed to `handoff/harness`, carrying an envelope with the note and real evaluated model deployment.
3. `client.py` uses MedHELM's injected `AutoClient` to call the chosen model **six times**. Only stage 1 receives the source note. Stages 2–6 receive only the previous completion; all stage outputs are returned together.
4. `metric.py` uses the existing predeclared strict source checker, counting separate **API/execution errors**, **unscorable handoff schemas**, **scorable field discrepancies**, and **final-passing/earlier-failing** trajectories. A missing schema is not automatically a medication-value error.
5. `run_specs.py` registers an optional experimental run entry.

No reference answer, expected dose or prior conversation history is sent to the model at stages 2–6. This uses **synthetic fictional medication labels only**, not patient records. The experimental task retains current and historical groups; it does not make clinical decisions.

## Local editable-MedHELM setup (candidate, not an upstream release)

Follow [MedHELM installation](https://medhelm.org/installation) to clone/install the package in a virtual environment. From your medication-handoff-evaluation checkout, with the MedHELM root known as `$MEDHELM_ROOT`:

```bash
# Choose the path to your already cloned, editable MedHELM checkout:
export MEDHELM_ROOT="$HOME/src/medhelm"

# The candidate adapter is a new method, so this OPTIONAL LOCAL DEVELOPMENT
# patch is needed. It checks the expected AdapterFactory text and refuses
# unknown layouts; it does not edit the remote MedHELM repository.
python3 -m medhelm_live_handoff.registration --medhelm-root "$MEDHELM_ROOT"

# Make this standalone package importable from MedHELM's working directory:
export PYTHONPATH="$PWD:$MEDHELM_ROOT/src:$PYTHONPATH"
```

Add this model-deployment entry to `$MEDHELM_ROOT/prod_env/model_deployments.yaml` (see [model_deployment.example.yaml](model_deployment.example.yaml)):

```yaml
model_deployments:
  - name: handoff/harness
    model_name: handoff/harness
    tokenizer_name: simple/tokenizer1
    max_sequence_length: 8192
    client_spec:
      class_name: "medhelm_live_handoff.client.MedicationHandoffLiveClient"
```

If `prod_env/model_deployments.yaml` already exists, **append the list item** under its existing `model_deployments:` key rather than overwriting it. Use a configured **MedHELM** evaluated model deployment; MedHELM reads `prod_env/credentials.conf`, not the standalone pilot's `OPENAI_API_KEY` automatically. See [HealthAdminBench MedHELM setup](https://medhelm.org/health_admin_bench).

Because MedHELM is run from its checkout, keep `PYTHONPATH` pointing to the medication-handoff-evaluation checkout. In the MedHELM working directory, start with a **one-case** smoke test using a real chat model already configured in MedHELM:

```bash
cd "$MEDHELM_ROOT"
medhelm-run --plugins medhelm_live_handoff.run_specs \
  --run-entries "medication_handoff_live:n_cases=1,seed=20261225,model=openai/gpt-4.1-2025-04-14,model_deployment=openai/gpt-4.1-2025-04-14" \
  --suite handoff-live-smoke --max-eval-instances 1 --num-threads 1
```

The concrete model ID and deployment are **examples**; use IDs configured in your MedHELM installation. This command is **not claimed to have been run successfully**. It may require adjustments if MedHELM's deployment registry or plugin loader has changed. A real-model smoke will incur six paid calls, plus any framework overhead.

For a full run, vary `n_cases` only after you verify the one-case smoke and document the exact model/deployment and checkout commit. Before proposing any public benchmark, run independent tests on complete model traces and have the maintainers validate the task and metrics.

## What integration does and doesn't solve

**Solved at source-code design level:** One MedHELM request can be mapped to six isolated model calls and a metric over all emitted stages, using MedHELM's `AutoClient`.

**Still open:** Framework integration test against a real MedHELM checkout, its native UI/runs/metric config, independent audit, review of clinical relevance, and maintainer approval. At present the 160 earlier structured trajectories showed zero confirmed factual errors; the partial role-based run demonstrated substantial **schema drift** but not proven medication-value corruption. Even a successful MedHELM execution does not automatically establish a meaningful new benchmark or an accepted upstream feature.

**Planned data contracts:** `id`, `current`, `historical` stay strict. `record_id` and renamed group keys remain schema deviations. A separate [post-hoc audit](../role_handoff_alias_audit.py) can examine information content under a narrow alternate interpretation, but does not rewrite benchmark scores.

## Proposed upstream review scope

If Juan agrees the task is useful, the proposed upstream change would include an equivalent package-local scenario, adapter, `Client`, deployment registry entry, metric, run spec and integration tests. The local `AdapterFactory` patch demonstrates that one new adaptation method is needed; ideally maintainers would land this as a small reviewed upstream change, not require manual patching by benchmark users.

Do not describe this project as integrated into or endorsed by MedHELM until the team accepts the contribution.
