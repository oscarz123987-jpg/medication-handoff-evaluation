# Trace Lineage — HAIME evaluator add-on (Microsoft-focused candidate)

**Independent contributor proposal.** This folder is a **self-contained Azure Functions evaluator add-on** designed to fit the public [Microsoft Healthcare AI Model Evaluator custom-add-on layout](https://github.com/microsoft/healthcare-ai-model-evaluator/blob/main/docs/custom_evaluation_addons.md). It has **not** been adopted, approved, or deployed by Microsoft.

It is **not** a MedHELM adapter. It has no dependency on MedHELM, OpenAI API keys, private patient data, or the original multi-turn research scripts.

## 1. Review and run locally — no Azure account required

From this folder (`functions/addons/trace_lineage`):

```bash
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
python3 -m trace_lineage.adapter --job sample_job.json --out /tmp/trace-lineage-result.json
python3 package.py --out /tmp/trace-lineage-addon.zip
```

The sample is fictional and deliberately correct; the tests also cover wrong/corrected fields, malformed identities, numeric equivalents, and invalid jobs. **No model calls** and no clinical data are used.

## 2. Integrate into a Microsoft HAIME checkout

A reviewer can copy **just this directory** (rather than taking the contributor's research repository or its MedHELM branches). Check out the dedicated contributor branch first, because the default branch does not contain this package:\n\n```bash\ngit clone --branch microsoft-haime-addon https://github.com/oscarz123987-jpg/medication-handoff-evaluation.git\n```\n\nThen copy the add-on into a Microsoft checkout, assumed to sit alongside that clone:

```bash
# From the root of the Microsoft healthcare-ai-model-evaluator checkout,
# assuming the contributor repo is cloned alongside it:
cp -R ../medication-handoff-evaluation/functions/addons/trace_lineage functions/addons/
cd functions/addons/trace_lineage
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
python3 package.py --out /tmp/trace-lineage-addon.zip
```

The deployment ZIP contains ONLY the Azure function, config, requirements, and `trace_lineage` evaluation package. It omits tests, research data, sample input and credentials. The add-on follows HAIME's published `evaluatorjobs/` input and `evaluatorresults/` output convention.

For a **separate, approved** Azure Function App with access to the correct storage account, the deployment command would be:

```bash
# Review resource group and app name; requires permitted Azure access.
az functionapp deployment source config-zip \
  --resource-group YOUR_RESOURCE_GROUP \
  --name YOUR_APPROVED_FUNCTION_APP \
  --src /tmp/trace-lineage-addon.zip
```

Do not deploy to anyone's Azure resources without authorization. Container setup, Arena UI registration, infrastructure config, and a real Azure/Azurite end-to-end test remain **unverified**.

## 3. Contract

An evaluation job is a JSON object with `metrics_type: "trace_lineage"` and:

- `model_run.dataset.instances[i].references[0].output.records`: ordered independent reference records, each with stable string `id` and consistently typed fields.
- Optional `fields_by_stage`: monotone list of scored field names available at each stage, whose final entry covers all reference fields.
- Optional `numeric_fields`: fields eligible for Decimal-equivalent comparisons (e.g. `5` and `5.0`); other fields require strict categorical equality.
- `model_run.results[i].completions.text`: JSON string of `{"stages":[{"stage_id":"extract","records":[...]},...]}`. The number of instances and results must match.

The complete, runnable [sample_job.json](sample_job.json) is the source of truth for the request shape. Output is an envelope containing `total_evaluations`, `successful_evaluations`, `invalid_evaluations`, `summary`, and `results` with per-instance metrics and stage events. Errors are reported as invalid evaluations rather than silently paired or corrected.

Azure Function entry point:

- **Trigger:** `evaluatorjobs/{name}`.
- **Output:** `evaluatorresults/{name}-trace-lineage-results.json`.
- **Routing:** requests other than `metrics_type=trace_lineage` are skipped without writing results; a dedicated app is still recommended.

The Azure trigger is separate from the portable Python evaluator: `trace_lineage/lineage.py` and `trace_lineage/adapter.py` can be imported into another service without Azure.

## 4. Purpose and limitations

The evaluator reports source-referenced **first observed incorrect field**, **new discrepancy after a correct observation**, **persistence**, **correction**, **invalid stage**, and **final correctness** per stable identity. This describes **observable field histories, not proven causal transmission**.

The intended value is a reusable, structured field-level event history rather than a claim of superior accuracy against HAIME's TBFact or any complete existing field-by-field checker. It does not parse medical free text, make prescribing decisions, or evaluate clinical consequences. The sample and unit tests are fictional engineering evidence; deployment and independent partner validation are still required.

**For Microsoft reviewers:** The entire proposed addition fits under `functions/addons/trace_lineage/`; it requires no edits to existing HAIME source code merely to run the standalone function. For Arena discoverability and an official deployment, coordinate with maintainers on accepted metrics routing, infrastructure, result representation, and test expectations before opening an upstream PR.
