"""Controlled, fully labeled trace-history comparison, not a real-model study.

Question: how much is visible from a final-only score, a binary per-stage
pass vector, an independent field-wise comparison, and the lineage report?

The independent field-wise comparator is deliberately strong: it can reconstruct
the same events. This is an engineering/interface benchmark, not a claim that
lineage creates information that complete stagewise comparisons lack.
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from .lineage import score_trace

REFERENCE = [
    {"id": "RX01", "drug": "Fictional-A", "dose_mg": "500", "route": "oral"},
    {"id": "RX02", "drug": "Fictional-B", "dose_mg": "250", "route": "enteral"},
]
STAGES = ("extract", "handoff_1", "handoff_2", "handoff_3")
NUMERIC_FIELDS = {"dose_mg"}
FIELDS = ("drug", "dose_mg", "route")
# Each deliberate mutation is labeled independently of the algorithm being tested.
# The value persists until a later replacement/correction explicitly restores it.
SCENARIOS = (
    ("clean", ()),
    ("transient_dose", ((1,"RX01","dose_mg","999"), (2,"RX01","dose_mg","500"))),
    ("persistent_dose", ((1,"RX01","dose_mg","999"),)),
    ("final_only_error", ((3,"RX01","dose_mg","999"),)),
    ("two_fields_same_stage", ((1,"RX01","dose_mg","999"),(1,"RX02","route","oral"),
                               (2,"RX01","dose_mg","500"),(2,"RX02","route","enteral"))),
    ("two_records_same_stage", ((1,"RX01","dose_mg","999"),(1,"RX02","dose_mg","999"),
                                (3,"RX01","dose_mg","500"),(3,"RX02","dose_mg","250"))),
    ("recurring_dose", ((1,"RX01","dose_mg","999"),(2,"RX01","dose_mg","500"),
                        (3,"RX01","dose_mg","999"))),
    ("wrong_initial_then_correct", ((0,"RX01","drug","Wrong-A"),
                                    (2,"RX01","drug","Fictional-A"))),
    ("staggered_errors", ((1,"RX01","route","enteral"),(2,"RX02","dose_mg","999"),
                          (3,"RX01","route","oral"))),
    ("corrected_last_stage", ((1,"RX01","dose_mg","999"),(3,"RX01","dose_mg","500"))),
    ("two_errors_one_persists", ((1,"RX01","dose_mg","999"),(2,"RX02","route","oral"),
                                 (3,"RX01","dose_mg","500"))),
    ("categorical_swap", ((1,"RX01","drug","Fictional-B"),(1,"RX02","drug","Fictional-A"),
                          (2,"RX01","drug","Fictional-A"),(2,"RX02","drug","Fictional-B"))),
)

def generate():
    examples=[]
    for name, mutations in SCENARIOS:
        base={row["id"]:copy.deepcopy(row) for row in REFERENCE}
        snapshots=[]
        for index,stage_id in enumerate(STAGES):
            for when,identifier,field,value in mutations:
                if when == index:
                    base[identifier][field]=value
            snapshots.append({"stage_id":stage_id,"records":[copy.deepcopy(base[r["id"]]) for r in REFERENCE]})
        # Produce the independently labeled truth using the PREDECLARED edit script.
        # First/changed/continued discrepancy episodes are distinct.
        expected=set()
        corrections=set()
        for i in range(len(STAGES)):
            for rec in REFERENCE:
                for key in FIELDS:
                    pair=(rec["id"],key)
                    now=snapshots[i]["records"][0 if pair[0]=="RX01" else 1][key] != rec[key]
                    before=(snapshots[i-1]["records"][0 if pair[0]=="RX01" else 1][key] != rec[key]) if i else False
                    if now and not before:
                        expected.add((STAGES[i],*pair))
                    if before and not now:
                        corrections.add((STAGES[i],*pair))
        examples.append({"name":name,"stages":snapshots,
                         "oracle_introductions":expected,"oracle_corrections":corrections})
    return examples

def _eq(field, actual, expected):
    # Independent, fixture-specific comparator (not score_trace internals).
    if field == "dose_mg":
        from decimal import Decimal
        try:
            return Decimal(str(actual))==Decimal(str(expected))
        except Exception:
            return False
    return actual == expected and type(actual)==type(expected)

def independent_field_diff(stages):
    """Independent complete per-field scoring baseline; knows reference and all stages."""
    previous={}
    starts=set()
    corrections=set()
    for stage in stages:
        current={}
        named={rec["id"]:rec for rec in stage["records"]}
        for expected in REFERENCE:
            record=named[expected["id"]]
            for field in FIELDS:
                pair=(expected["id"],field)
                wrong=not _eq(field,record.get(field),expected[field])
                current[pair]=wrong
                before=previous.get(pair,False)
                if wrong and not before:
                    starts.add((stage["stage_id"],*pair))
                if before and not wrong:
                    corrections.add((stage["stage_id"],*pair))
        previous=current
    return starts,corrections

def compare():
    cases=generate()
    case_rows=[]
    counts={"final_only":0,"binary_stagewise":0,"independent_fieldwise":0,"lineage":0}
    total_intro=sum(len(c["oracle_introductions"]) for c in cases)
    total_corrections=sum(len(c["oracle_corrections"]) for c in cases)
    for case in cases:
        reported=score_trace(REFERENCE,case["stages"],numeric_fields=NUMERIC_FIELDS)
        oracle=case["oracle_introductions"]
        oracle_corrections=case["oracle_corrections"]
        final=reported["metrics"]["final_exact_match"]
        per_stage=tuple(stage["correct_against_reference"] for stage in reported["stages"])
        independent, independent_corrections=independent_field_diff(case["stages"])
        lineage={
            (event["stage_id"],event["record_id"],event["field"])
            for stage in reported["stages"] for event in stage["events"]
            if event["kind"] in ("first_observed_error","introduced_after_correct")
        }
        lineage_corrections={
            (event["stage_id"],event["record_id"],event["field"])
            for stage in reported["stages"] for event in stage["events"]
            if event["kind"]=="correction"
        }
        # A binary score cannot name which field needs repair, by definition.
        # Do not turn its inability to report field IDs into a claim that full
        # per-stage reference evaluation cannot derive those fields.
        if not oracle:
            counts["final_only"]+=int(final is True)
            counts["binary_stagewise"]+=int(all(per_stage))
        counts["independent_fieldwise"]+=int(independent==oracle and independent_corrections==oracle_corrections)
        counts["lineage"]+=int(lineage==oracle and lineage_corrections==oracle_corrections)
        case_rows.append({
            "case":case["name"],"source":"MANUALLY_SCRIPTED_FIXTURE_NOT_MODEL_OUTPUT",
            "oracle_introductions":[list(x) for x in sorted(oracle)],
            "oracle_corrections":[list(x) for x in sorted(oracle_corrections)],
            "final_exact_match":final,"stage_pass_vector":list(per_stage),
            "independent_fieldwise_exact_oracle":independent==oracle and independent_corrections==oracle_corrections,
            "lineage_exact_oracle":lineage==oracle and lineage_corrections==oracle_corrections,
            "lineage_introductions":[list(x) for x in sorted(lineage)],
            "lineage_corrections":[list(x) for x in sorted(lineage_corrections)],
        })
    return {
        "study":"Controlled scripted trace-transition fixture comparison; NOT real-model evidence",
        "cases":len(cases),"oracle_intro_events":total_intro,
        "oracle_correction_events":total_corrections,
        "final_only_correctly_identified_no_error_cases":counts["final_only"],
        "binary_stagewise_correctly_identified_no_error_cases":counts["binary_stagewise"],
        "independent_full_field_diff_exact_case_matches":counts["independent_fieldwise"],
        "lineage_exact_case_matches":counts["lineage"],
        "comparison_notes":[
            "Final and binary-stage scores are reported as information summaries, not competing full-field detectors.",
            "An independently implemented full field-by-field comparison can derive all the same observed transitions.",
            "No empirical superiority, scientific novelty, better repair decisions, or clinical benefits established.",
            "HAIME's TBFact evaluator was NOT run; this is not a TBFact head-to-head benchmark.",
        ],
        "cases_detail":case_rows,
    }

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",default="haime_trace_addon/CONTROLLED_COMPARISON.json")
    args=parser.parse_args()
    result=compare()
    Path(args.out).parent.mkdir(parents=True,exist_ok=True)
    Path(args.out).write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="cases_detail"},indent=2))

if __name__=="__main__":
    main()
