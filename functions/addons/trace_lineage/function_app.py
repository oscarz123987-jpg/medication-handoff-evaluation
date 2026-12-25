"""Standalone HAIME Azure Functions evaluator add-on.

Matches Microsoft's published evaluatorjobs -> evaluatorresults convention.
This handles *only* jobs with metrics_type == trace_lineage; unrelated jobs
are ignored without writing a result. No LLM calls or medical advice.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

import azure.functions as func
from trace_lineage.adapter import evaluate_job

app = func.FunctionApp()


@app.function_name(name="TraceLineageEvaluator")
@app.blob_trigger(
    arg_name="blob",
    path="evaluatorjobs/{name}",
    connection="AzureWebJobsStorage",
)
@app.blob_output(
    arg_name="outputBlob",
    path="evaluatorresults/{name}-trace-lineage-results.json",
    connection="AzureWebJobsStorage",
)
def evaluate_trace_lineage(blob: func.InputStream, outputBlob: func.Out[str]):
    """Evaluate a single HAIME job. Azure handles retries for execution failure."""
    try:
        job = json.loads(blob.read().decode("utf-8"))
    except (ValueError, UnicodeError):
        # Shared evaluatorjobs containers may contain unrelated traffic.
        # Invalid JSON cannot be attributed to this add-on, so don't poison it.
        logging.warning("Skipping non-JSON evaluator blob: %s", blob.name)
        return
    if not isinstance(job, dict) or job.get("metrics_type") != "trace_lineage":
        return

    try:
        report = evaluate_job(job)
        report.update({
            "metrics_type": "trace_lineage",
            "job_id": job.get("job_id", blob.name),
            "processed_at": datetime.now(timezone.utc).isoformat(),
        })
        outputBlob.set(json.dumps(report, sort_keys=True))
    except (ValueError, TypeError, KeyError) as exc:
        logging.exception("Trace-lineage job rejected: %s", blob.name)
        outputBlob.set(json.dumps({
            "evaluation_type": "trace_lineage",
            "metrics_type": "trace_lineage",
            "job_id": job.get("job_id", blob.name),
            "status": "invalid_job",
            "error": type(exc).__name__,
            "message": str(exc),
        }, sort_keys=True))
        # Blob output includes machine-readable rejection; do not retry invalid
        # structured jobs endlessly or incorrectly treat them as a pass.


@app.function_name(name="TraceLineageHealthCheck")
@app.route(route="trace-lineage-health", auth_level=func.AuthLevel.ANONYMOUS, methods=["GET"])
def health(_req: func.HttpRequest) -> func.HttpResponse:
    return func.HttpResponse(
        json.dumps({"status": "ok", "service": "trace-lineage-evaluator"}),
        mimetype="application/json",
    )
