# Microsoft HAIME — isolated integration proposal

This branch contains **one** Microsoft-focused change under [functions/addons/trace_lineage/](functions/addons/trace_lineage/). It is separate from the MedHELM experimental integration and can be reviewed as a small optional HAIME evaluator add-on.

- [Quick-start and input contract](functions/addons/trace_lineage/README.md)
- [Function App entrypoint](functions/addons/trace_lineage/function_app.py)
- [Portable field-history algorithm](functions/addons/trace_lineage/trace_lineage/lineage.py)
- [Offline sample job](functions/addons/trace_lineage/sample_job.json)
- [Regression tests](functions/addons/trace_lineage/tests/test_addon.py)

## Scope

The evaluator consumes **pre-existing structured multi-stage outputs** with stable record identities and independently provided references. It reports observed discrepancy onset, persistence, correction, final correctness, and schema failure. It does not generate traces or supply an LLM, so HAIME users must already have the multi-stage outputs in the supplied `ModelRun` job.

This is not a production deployment, an upstream Microsoft PR, or a clinically verified application. The Microsoft team's approval and tests against their deployed Arena/Function App environments remain necessary.

## Branch separation

The MedHELM six-call benchmark, role-based medication studies, large trace captures and other research artifacts remain in the independent `medhelm-multiturn-pilot` branch and are **not prerequisites** for this HAIME add-on. To inspect just the Microsoft change against the original main branch, review the dedicated pull request.
