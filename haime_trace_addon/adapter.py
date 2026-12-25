"""Offline HAIME-style evaluator envelope and adapter for existing stress traces.

This uses the public HAIME evaluator-job input/output pattern, not an actual
deployed Azure Function. No dependency on Microsoft code or Azure credentials.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

from .lineage import TraceValidationError, score_trace, summarize

NUMERIC_STRESS_FIELDS={
    "dose_value","concentration_mg_per_ml","frequency_per_day",
    "dose_mg","ml_per_dose","mg_per_day","ml_per_day","mg_per_week","ml_per_week"
}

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
        "integration_status":"offline_HAIME_style_contract_not_deployed",
    }

def stress_row_to_job_instance(row):
    """Adapt a recorded stress_pilot.py trajectory; no model inference occurs."""
    from stress_pilot import fields_for, STAGE_NAMES
    if len(row["outputs"])!=10:
        raise TraceValidationError("Expected 10 recorded stress outputs")
    originals=row["source"]
    reference=row["reference"]
    if {entry["id"] for entry in originals} != set(reference):
        raise TraceValidationError("Source/reference mismatch")
    steps=[]
    for step,raw in enumerate(row["outputs"],start=1):
        try:
            parsed=json.loads(raw)
        except (ValueError,TypeError):
            parsed={}
        steps.append({"stage_id":STAGE_NAMES[step-1],
                      "records":parsed.get("medications") if isinstance(parsed,dict) else None})
    spec={"records":list(reference.values()),
          "fields_by_stage":[list(set(fields_for(step)) - {"id"}) for step in range(1,11)],
          "numeric_fields":sorted(NUMERIC_STRESS_FIELDS)}
    return {"instance":{"id":row["case_id"],"references":[{"output":spec}]},
            "result":{"completions":{"text":json.dumps({"stages":steps})}}}

def evaluate_stress_jsonl(input_path,output_path):
    rows=[]
    for line in Path(input_path).read_text().splitlines():
        if line.strip():
            rows.append(json.loads(line))
    job={"model_run":{"dataset":{"instances":[]},"results":[]}}
    for row in rows:
        pair=stress_row_to_job_instance(row)
        job["model_run"]["dataset"]["instances"].append(pair["instance"])
        job["model_run"]["results"].append(pair["result"])
    report=evaluate_job(job)
    Path(output_path).write_text(json.dumps(report,indent=2)+"\n")
    return report

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--stress-jsonl",required=True)
    parser.add_argument("--out",default="haime_lineage_audit.json")
    args=parser.parse_args()
    report=evaluate_stress_jsonl(args.stress_jsonl,args.out)
    print(json.dumps({"summary":report["summary"],"successful_evaluations":report["successful_evaluations"],
                      "invalid_evaluations":report["invalid_evaluations"]},indent=2))

if __name__=="__main__":
    main()
