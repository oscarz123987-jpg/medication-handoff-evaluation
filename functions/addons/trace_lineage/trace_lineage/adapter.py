"""HAIME-style evaluator job adapter for multistage structured trace scoring.

Matches the documented Microsoft add-on model_run envelope. All references and
trace content are supplied by the caller; the evaluator never generates them.
"""
from __future__ import annotations
import argparse
import json

from .lineage import TraceValidationError, score_trace, summarize

def _completion_text(completions):
    if isinstance(completions,str):
        return completions
    if isinstance(completions,dict) and isinstance(completions.get("text"),str):
        return completions["text"]
    raise TraceValidationError("Expected a text completion (string or {'text': string})")

def evaluate_job(job):
    """A conservative subset of HAIME's documented evaluator job shape.

    Trace-specific reference contract:
      instance.references[0].output = {
        "records": [...],
        "fields_by_stage": [[field names], ...],  # optional
        "numeric_fields": [field names]            # optional
      }
    Result completion text contains {"stages":[{"stage_id":..,"records":[...]},...]}.
    We deliberately refuse misaligned instances/results rather than silently zip.
    """
    try:
        run=job["model_run"]
        inputs=run["dataset"]["instances"]
        outputs=run["results"]
    except (KeyError,TypeError) as exc:
        raise TraceValidationError("Missing model_run.dataset.instances/results") from exc
    if not isinstance(inputs,list) or not isinstance(outputs,list) or len(inputs)!=len(outputs):
        raise TraceValidationError("instances and results must be equally sized arrays")
    findings=[]
    for idx,(instance,result) in enumerate(zip(inputs,outputs)):
        try:
            ref=instance["references"][0]["output"]
            raw=_completion_text(result["completions"])
            trace=json.loads(raw)
            details=score_trace(
                ref["records"],trace["stages"],
                fields_by_stage=ref.get("fields_by_stage"),
                numeric_fields=ref.get("numeric_fields"),
            )
        except (ValueError,KeyError,TypeError,IndexError) as exc:
            findings.append({"instance_id":instance.get("id",str(idx)) if isinstance(instance,dict) else str(idx),
                             "error":"invalid_evaluation_instance","error_detail":str(exc)})
            continue
        findings.append({"instance_id":instance.get("id",str(idx)),
                         "metrics":details["metrics"],"details":details})
    good=[r["details"] for r in findings if "details" in r]
    return {
        "evaluation_type":"trace_lineage",
        "total_evaluations":len(findings),
        "successful_evaluations":len(good),
        "invalid_evaluations":len(findings)-len(good),
        "summary":summarize(good),
        "results":findings,
        "integration_status":"evaluator_addon_candidate_not_upstream_registered",
    }


def main():
    """Local, credential-free evaluation of a standard HAIME job JSON file."""
    parser=argparse.ArgumentParser(description="Evaluate a HAIME trace-lineage job JSON")
    parser.add_argument("--job",required=True)
    parser.add_argument("--out",required=True)
    args=parser.parse_args()
    from pathlib import Path
    data=json.loads(Path(args.job).read_text(encoding="utf-8"))
    if data.get("metrics_type") != "trace_lineage":
        parser.error("Expected metrics_type=trace_lineage")
    report=evaluate_job(data)
    Path(args.out).write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(json.dumps({"successful_evaluations":report["successful_evaluations"],
                      "invalid_evaluations":report["invalid_evaluations"],
                      "summary":report["summary"]},indent=2))

if __name__=="__main__":
    main()
