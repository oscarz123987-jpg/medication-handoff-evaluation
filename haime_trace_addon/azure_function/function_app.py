"""Candidate HAIME evaluator Azure Function.

Requires azure-functions and deployment package containing haime_trace_addon/.
Not deployed and not registered with any Microsoft application.
"""
import json
import logging
from datetime import datetime, timezone

import azure.functions as func
from haime_trace_addon.adapter import evaluate_job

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
    """Emit a structured result even when a job is malformed."""
    try:
        job=json.loads(blob.read().decode("utf-8"))
        if job.get("metrics_type") != "trace_lineage":
            # Standalone app expects exclusively trace_lineage jobs;
            # enforce this rather than accidentally consuming ordinary evaluator work.
            raise ValueError("Expected metrics_type=trace_lineage")
        result=evaluate_job(job)
        result["processed_at"]=datetime.now(timezone.utc).isoformat()
        result["job_id"]=job.get("job_id",blob.name)
        outputBlob.set(json.dumps(result))
    except (ValueError,KeyError,TypeError) as exc:
        logging.exception("Trace lineage evaluation rejected job %s",blob.name)
        outputBlob.set(json.dumps({
            "evaluation_type":"trace_lineage",
            "status":"invalid_job",
            "job_id":blob.name,
            "error":type(exc).__name__,
            "message":str(exc),
        }))
        raise

@app.function_name(name="TraceLineageHealthCheck")
@app.route(route="trace-lineage-health",auth_level=func.AuthLevel.ANONYMOUS)
def health(req: func.HttpRequest) -> func.HttpResponse:
    return func.HttpResponse(json.dumps({"status":"ok","service":"trace-lineage-prototype"}),
                             mimetype="application/json")
