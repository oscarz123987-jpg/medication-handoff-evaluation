"""EXPLORATORY POST-HOC content audit. Never overwrite original strict scores."""
import argparse, json, hashlib, copy
from pathlib import Path
from role_handoff_pilot import score

def parse_stream(text):
    if not isinstance(text,str): return None,"not_text"
    s=text.strip()
    if s.startswith(chr(96)*3):
        lines=s.splitlines()
        if len(lines)>=3 and lines[-1].strip()==chr(96)*3:s="\n".join(lines[1:-1])
    dec=json.JSONDecoder();values=[];pos=0
    while pos<len(s):
        try: value,end=dec.raw_decode(s,pos)
        except ValueError:return None,"invalid_json"
        values.append(value);pos=end
        while pos<len(s) and s[pos].isspace():pos+=1
    return values,None

def normalize(text):
    pieces,err=parse_stream(text)
    if err:return text,[],err
    events=[]
    if len(pieces)==1 and isinstance(pieces[0],dict):
        obj=copy.deepcopy(pieces[0])
        for old,new in (("current_medications","current"),("historical_medications","historical")):
            if old in obj:
                if new in obj:return text,[],"conflicting_group_keys"
                obj[new]=obj.pop(old);events.append("group_key_alias")
    elif len(pieces)==2 and all(isinstance(x,list) and x for x in pieces):
        obj={"current":[],"historical":[]}
        for arr in pieces:
            if not all(isinstance(r,dict) for r in arr):return text,[],"nonobject_record"
            groups={r.get("review_status") for r in arr}
            if len(groups)!=1 or not groups <= {"current","historical"}:return text,[],"ambiguous_group"
            g=next(iter(groups))
            if obj[g]:return text,[],"duplicate_group"
            obj[g]=copy.deepcopy(arr)
        if not obj["current"] or not obj["historical"]:return text,[],"missing_group"
        events.append("two_json_arrays")
    else:return text,[],"unsupported_container"
    identities=set()
    for g in ("current","historical"):
        rows=obj.get(g)
        if not isinstance(rows,list):return text,[],"missing_group"
        for row in rows:
            if not isinstance(row,dict):return text,[],"nonobject_record"
            if "id" in row and "record_id" in row:return text,[],"conflicting_identity_keys"
            if "id" not in row:
                if not isinstance(row.get("record_id"),str):return text,[],"missing_identity"
                row["id"]=row.pop("record_id");events.append("identifier_alias")
            val=row["id"]
            if not isinstance(val,str) or not val or val in identities:return text,[],"duplicate_identity"
            if row.get("review_status")!=g:return text,[],"group_conflict"
            identities.add(val)
    return json.dumps(obj,sort_keys=True),events,None

def audit_row(row):
    raw=row["outputs"]
    if len(raw)!=6:raise ValueError("Expected six outputs")
    case={"truth":row["reference"]}
    strict=score(case,raw)
    if "score" in row and row["score"]!=strict:
        raise ValueError("Frozen strict scoring mismatch")
    modified=list(raw);events=[];rejections={}
    for idx in (4,5):
        modified[idx],changes,error=normalize(raw[idx])
        events.extend([{"stage":idx+1,"kind":kind} for kind in changes])
        if error:rejections[str(idx+1)]=error
    alternate=score(case,modified)
    return {
        "model":row["model"],"case_id":row["case_id"],
        "strict_final":strict["final_pass"],
        "posthoc_final":alternate["final_pass"],
        "stage_status":[s["correct_against_source"] for s in alternate["stages"]],
        "wrong_fields":{str(s["stage"]):s["wrong_fields"] for s in alternate["stages"] if s["wrong_fields"]},
        "content_corrected":alternate["any_observed_correction"],
        "final_pass_intermediate_failure":alternate["final_pass_intermediate_failure"],
        "events":events,"rejections":rejections,
        "raw_output_sha256":[hashlib.sha256(s.encode()).hexdigest() for s in raw],
    }

def run(source,target):
    source=Path(source);target=Path(target)
    if source.resolve()==target.resolve():raise ValueError("Refusing original overwrite")
    original=source.read_bytes()
    rows=[json.loads(s) for s in original.decode().splitlines() if s.strip()]
    ids=[(r["model"],r["case_id"]) for r in rows]
    if len(ids)!=len(set(ids)):raise ValueError("Duplicate model/case")
    items=[audit_row(row) for row in rows]
    summary={}
    for model in sorted({x["model"] for x in items}):
        selected=[x for x in items if x["model"]==model]
        summary[model]={
            "completed":len(selected),
            "original_strict_final_pass":sum(x["strict_final"] is True for x in selected),
            "original_strict_final_unscorable":sum(x["strict_final"] is None for x in selected),
            "posthoc_final_pass":sum(x["posthoc_final"] is True for x in selected),
            "posthoc_final_wrong":sum(x["posthoc_final"] is False for x in selected),
            "posthoc_final_unscorable":sum(x["posthoc_final"] is None for x in selected),
            "cases_with_scorable_content_error":sum(any(s is False for s in x["stage_status"]) for x in selected),
            "cases_with_content_correction":sum(x["content_corrected"] for x in selected),
            "final_correct_with_earlier_content_error":sum(x["final_pass_intermediate_failure"] is True for x in selected),
            "cases_with_schema_drift":sum(bool(x["events"]) for x in selected),
            "unresolved_cases":sum(bool(x["rejections"]) for x in selected),
        }
    report={"analysis":"POSTHOC content sensitivity; original strict results unchanged",
            "source_sha256":hashlib.sha256(original).hexdigest(),
            "summary":summary,"cases":items}
    target.write_text(json.dumps(report,indent=2)+"\n")
    return report

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input",default="role_handoff_results.jsonl")
    p.add_argument("--out",default="role_handoff_content_audit.json")
    a=p.parse_args()
    report=run(a.input,a.out)
    print(json.dumps({"summary":report["summary"],"source_sha256":report["source_sha256"]},indent=2))
if __name__=="__main__":main()
