"""Offline forensic audit of completed 400-call early-vs-final intervention experiment.

Does NOT infer causal reasons from unobserved trajectories or claim that
guardrail-repaired outputs have valid downstream completions. Results are
observational and original raw traces are never overwritten.

Usage:
 python medhelm_intervention_forensics.py \
   --source role_handoff_gpt4o_mini_followup.jsonl \
   --intervention medhelm_intervention_results.jsonl \
   --out medhelm_intervention_forensics.json
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

from handoff_detection_comparison import score_stage
from medhelm_intervention_comparison import prepare, validate_study, summarize
from medhelm_handoff_guardrail import replay_diagnostics
from role_handoff_content_audit import normalize, parse_stream
from role_handoff_pilot import parse_json, as_map
from collections import Counter



def classify_stage5(raw, expected_source):
    """Diagnose structural failure without inventing IDs or reparsing facts as correct."""
    canonical, transformations, rejection = normalize(raw)
    if rejection:
        fragments, syntax_problem = parse_stream(raw)
        kinds = [type(piece).__name__ for piece in fragments] if fragments is not None else []
        return {"category": "normalization_rejected", "reason": rejection,
                "fragment_types": kinds, "syntax_problem": syntax_problem}
    obj = parse_json(canonical)
    actual = as_map(obj)
    expected = as_map(expected_source)
    if actual is None:
        return {"category": "identity_structure_invalid", "reason": "invalid_identity_or_group",
                "normalizations": transformations}
    if any(set(actual[g]) != set(expected[g]) for g in expected):
        return {"category": "identity_set_mismatch", "reason": "missing_or_extra_record",
                "normalizations": transformations,
                "count_delta_by_group":{g:len(actual[g])-len(expected[g]) for g in expected}}
    return {"category": "structurally_scorable", "reason": None,
            "normalizations": transformations}

def examine(original_rows, intervention_rows):
    originals={x["case_id"]:x for x in original_rows}
    if len(originals)!=50:
        raise ValueError("Expected unique 50 frozen originals")
    if len(intervention_rows)!=50 or len({x["case_id"] for x in intervention_rows})!=50:
        raise ValueError("Expected 50 unique paired intervention records")
    report=[]
    for row in sorted(intervention_rows,key=lambda x:x["case_id"]):
        ident=row["case_id"]
        if ident not in originals:
            raise ValueError(f"Foreign intervention case {ident}")
        original=originals[ident]
        stage2=prepare(original)
        if row["common_stage2_sha256"]!=stage2["common_stage2_sha256"]:
            raise ValueError(f"Changed shared stage-2 prefix for {ident}")
        arm_report={}
        for arm in ("early","final"):
            result=row["arm_results"][arm]
            if len(result["outputs"])!=4:
                raise ValueError(f"Wrong number of stage 3-6 outputs {ident}/{arm}")
            trace=list(original["outputs"][:2])
            trace[1]=stage2[arm]
            trace.extend(result["outputs"])
            check=[score_stage({"source":original["source"],"outputs":trace},i)
                   for i in range(1,7)]
            original_final=result["final_check"]
            if check[-1]["status"]!=original_final["status"]:
                raise ValueError(f"Stored score not reproducible {ident}/{arm}")
            forensic={
                "stage_status":[x["status"] for x in check],
                "stage5_diagnostic":classify_stage5(trace[4],original["source"]),
                "stage_issues":[{"stage":x["stage"],"issue":x["issue"]} for x in check if x["issue"]],
                "stage_wrong_fields":{str(x["stage"]):[str(e["id"])+"."+str(e["field"]) for e in x["errors"]] for x in check if x["errors"]},
                "first_wrong_stage":next((x["stage"] for x in check
                    if x["status"]=="factually_wrong"),None),
                "first_unscorable_stage":next((x["stage"] for x in check
                    if x["status"]=="unscorable_schema"),None),
                "final_status":check[-1]["status"],
                "wrong_final_fields":[f"{e['id']}.{e['field']}"
                    for e in check[-1]["errors"]],
                "gate_replay":replay_diagnostics({"case_id":ident,"outputs":trace}),
                "final_patch":result.get("final_patch"),
            }
            arm_report[arm]=forensic
        ea=arm_report["early"]["final_status"]=="factually_correct"
        fa=arm_report["final"]["final_status"]=="factually_correct"
        report.append({"case_id":ident,"paired_result":
            "both" if ea and fa else "early_only" if ea else
            "final_only" if fa else "neither","arms":arm_report})
    summary={
        "cases":len(report),
        "early_only":[r["case_id"] for r in report if r["paired_result"]=="early_only"],
        "final_only":[r["case_id"] for r in report if r["paired_result"]=="final_only"],
        "both":sum(r["paired_result"]=="both" for r in report),
        "neither":sum(r["paired_result"]=="neither" for r in report),
        "early_first_unscorable_by_stage":{
            str(i):sum(r["arms"]["early"]["first_unscorable_stage"]==i for r in report)
            for i in range(1,7)
        },
        "final_first_unscorable_by_stage":{
            str(i):sum(r["arms"]["final"]["first_unscorable_stage"]==i for r in report)
            for i in range(1,7)
        },
        "early_first_wrong_by_stage":{
            str(i):sum(r["arms"]["early"]["first_wrong_stage"]==i for r in report)
            for i in range(1,7)
        },
        "stage5_detailed_reasons_by_arm":{
            arm:dict(Counter(
                row["arms"][arm]["stage5_diagnostic"]["category"] + ":" +
                str(row["arms"][arm]["stage5_diagnostic"]["reason"])
                for row in report
                if row["arms"][arm]["stage_status"][4] == "unscorable_schema"
            )) for arm in ("early","final")
        },
        "stage4_wrong_field_types_by_arm":{
            arm:dict(Counter(
                field.split(".",1)[1] for row in report
                for field in row["arms"][arm]["stage_wrong_fields"].get("4",[])
            )) for arm in ("early","final")
        },
        "stage5_issue_counts_by_arm":{
            arm:{issue:sum(any(x["stage"]==5 and x["issue"]==issue for x in row["arms"][arm]["stage_issues"]) for row in report)
                 for issue in sorted({x["issue"] for row in report for x in row["arms"][arm]["stage_issues"] if x["stage"]==5})}
            for arm in ("early","final")
        },
        "stage4_wrong_cases_by_arm":{
            arm:[row["case_id"] for row in report if row["arms"][arm]["stage_wrong_fields"].get("4")]
            for arm in ("early","final")
        },
        "final_first_wrong_by_stage":{
            str(i):sum(r["arms"]["final"]["first_wrong_stage"]==i for r in report)
            for i in range(1,7)
        },
    }
    return {"status":"RETROSPECTIVE_FORENSIC_DIAGNOSIS_NOT_NEW_TRIAL",
            "summary":summary,"cases":report,
            "limitations":[
              "Separate arm model randomness can affect paired case outcomes.",
              "A gate replay stops at first repair; it never assumes saved downstream outputs would recur.",
              "The stagewise checker has post-hoc alias normalization and requires source identity.",
              "No improved guardrail result is claimed without fresh continuation calls.",
            ]}


def run(source, intervention, output):
    src,dst,reportpath=map(Path,(source,intervention,output))
    if len({src.resolve(),dst.resolve(),reportpath.resolve()})!=3:
        raise ValueError("Output must not overwrite either original input")
    raw_src=src.read_bytes()
    originals,source_hash=validate_study(raw_src)
    raw_intervention=dst.read_bytes()
    rows=[json.loads(line) for line in raw_intervention.decode().splitlines() if line.strip()]
    if any(r.get("source_sha256")!=source_hash for r in rows):
        raise ValueError("Intervention source hash mismatch")
    result=examine(originals,rows)
    result["original_source_sha256"]=source_hash
    result["intervention_sha256"]=hashlib.sha256(raw_intervention).hexdigest()
    reportpath.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",default="role_handoff_gpt4o_mini_followup.jsonl")
    p.add_argument("--intervention",default="medhelm_intervention_results.jsonl")
    p.add_argument("--out",default="medhelm_intervention_forensics.json")
    args=p.parse_args()
    summary=run(args.source,args.intervention,args.out)
    print(json.dumps(summary["summary"],indent=2,sort_keys=True))


if __name__=="__main__":
    main()
