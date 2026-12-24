# Candidate Azure Function wrapper — NOT DEPLOYED

A minimal entrypoint using HAIME's published `evaluatorjobs/` → `evaluatorresults/` add-on pattern.

- One Azure Blob input containing an evaluation job with `metrics_type: "trace_lineage"` and `model_run` as documented in [../README.md](../README.md).
- Output to `evaluatorresults/{name}-trace-lineage-results.json`.
- The app requires the whole `haime_trace_addon` package alongside the function entrypoint. Building a deployment package, running local Azurite integration, registering metrics in the Arena UI, and team agreement are **not done**.
- Other job types are refused instead of accidentally evaluated. Use a dedicated function app and configure routing appropriately.
- This wrapper has not been tested on Azure. Offline scoring and adapter tests are covered by CI.

Do not deploy to a Microsoft tenant or claim upstream integration without approval from the maintainers.
