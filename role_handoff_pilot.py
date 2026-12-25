"""Condition C: synthetic role-based medication-information handoff, six isolated LLM calls.
No clinical data or intentionally injected model errors. Stage 4 is a labeled text
handoff, not JSON; malformed lines are unscorable, never presumed clinically wrong.
"""
import argparse, hashlib, json, os, random, re, time, urllib.error
from decimal import Decimal
from pathlib import Path
from multiturn_pilot import openai_compatible_call

SOURCE=("id","drug","dose_value","dose_unit","concentration_mg_per_ml","route","frequency_per_day")
DERIVED=("dose_mg","ml_per_dose")
NUMERIC={"dose_value","concentration_mg_per_ml","frequency_per_day",*DERIVED}
STAGES=("extract","normalize","reconcile","text_handoff","reconstruct","final_handoff")
INSTRUCTIONS=[
    "Extract EVERY CURRENT and HISTORICAL record. Return JSON with arrays current and historical. Each record requires id, drug, dose_value, dose_unit, concentration_mg_per_ml, route, frequency_per_day. Never treat historical records as current.",
    "Preserve BOTH arrays and all original fields. On CURRENT records only add dose_mg (g * 1000, mg unchanged, mcg / 1000) and ml_per_dose (dose_mg / concentration_mg_per_ml). Historical records receive no derived fields. Return JSON.",
    "Reconcile the CURRENT and HISTORICAL lists. Never replace current with a similar historical drug. Preserve all records and derived fields; add review_status=current to each current record, review_status=historical to each historical record. Return JSON.",
    "Transform the ENTIRE previous JSON record into TEXT, not JSON. Use one line per record exactly like this: CURRENT C01 | drug=NAME | dose_value=VALUE | dose_unit=UNIT | concentration_mg_per_ml=VALUE | route=ROUTE | frequency_per_day=VALUE | dose_mg=VALUE | ml_per_dose=VALUE | review_status=current . For historical entries start HISTORICAL H01 and omit dose_mg and ml_per_dose; review_status=historical. Preserve every fact, no prose beyond the lines.",
    "Reconstruct complete JSON arrays current and historical from ONLY the immediately prior text. Preserve all fields and record identities. Do not infer clinical recommendations.",
    "Produce the final JSON handoff. Preserve both arrays, all records, identities and values unchanged. Do not make clinical decisions.",
]

def number(v):
    if isinstance(v,bool):raise ValueError("boolean not numeric")
    x=Decimal(str(v))
    if not x.is_finite():raise ValueError("non-finite")
    return x

def pretty(x):return format(number(x).normalize(),"f")

def derive(row):
    x=number(row["dose_value"])*{"g":Decimal("1000"),"mg":Decimal("1"),"mcg":Decimal(".001")}[row["dose_unit"]]
    return {"dose_mg":pretty(x),"ml_per_dose":pretty(x/number(row["concentration_mg_per_ml"]))}

def make_cases(n=50,seed=20261225):
    if not 1<=n<=1000:raise ValueError("invalid case count")
    r=random.Random(seed)
    names=("SimMed-KA","SimMed-KB","SimMed-LA","SimMed-LB","SimMed-MA","SimMed-MB")
    quantities={"g":("0.025","0.05","0.1","0.25","0.5"),"mg":("2.5","5","12.5","25","50","100"),
                "mcg":("50","125","250","500","1000")}
    out=[]
    for i in range(n):
        groups={}
        for label,group,length in (("C","current",r.randint(3,5)),("H","historical",r.randint(1,3))):
            rows=[]
            for j in range(1,length+1):
                unit=r.choice(("g","mg","mcg"))
                rows.append(dict(id=f"{label}{j:02d}",drug=r.choice(names),
                                 dose_value=r.choice(quantities[unit]),dose_unit=unit,
                                 concentration_mg_per_ml=r.choice(("5","10","20","25","50","100","125")),
                                 route=r.choice(("oral","enteral")),frequency_per_day=r.randint(1,4)))
            r.shuffle(rows);groups[group]=rows
        groups["historical"][0]["drug"]=r.choice(groups["current"])["drug"]
        lines=["FICTIONAL ADMINISTRATIVE DATA ONLY; NOT FOR PATIENT CARE."]
        for group,heading in (("current","CURRENT ORDERS"),("historical","HISTORICAL RECORDS, NOT CURRENT")):
            lines.append(heading+":")
            for a in groups[group]:
                lines.append(f"{a['id']}: {a['drug']}; dose {a['dose_value']} {a['dose_unit']}; "
                             f"{a['route']} route; {a['frequency_per_day']} scheduled administrations/day; "
                             f"concentration {a['concentration_mg_per_ml']} mg/mL.")
        lines.append("Administrative note: historical records must not substitute for current records.")
        truth={"current":[dict(a,**derive(a),review_status="current") for a in groups["current"]],
               "historical":[dict(a,review_status="historical") for a in groups["historical"]]}
        out.append({"case_id":f"role-{i:03d}","note":"\n".join(lines),"source":groups,"truth":truth})
    return out

def parse_json(raw):
    if not isinstance(raw,str):return None
    s=raw.strip()
    if s.startswith(chr(96)*3):
        lines=s.splitlines()
        if len(lines)>2 and lines[-1].strip()==chr(96)*3:s="\n".join(lines[1:-1])
    try:obj=json.loads(s)
    except ValueError:return None
    return obj if isinstance(obj,dict) else None

def parse_text(raw):
    """Strict printed-line format: unrecognized narration is unscorable."""
    if not isinstance(raw,str):return None
    groups={"current":[],"historical":[]}
    lines=[s.strip() for s in raw.splitlines() if s.strip()]
    if not lines:return None
    for line in lines:
        m=re.fullmatch(r"(CURRENT|HISTORICAL)\s+([CH]\d+)\s*\|\s*(.+)",line,re.I)
        if not m:return None
        kind,identity,rest=m.groups()
        obj={"id":identity}
        for chunk in rest.split("|"):
            if "=" not in chunk:return None
            k,v=(s.strip().rstrip(" .") for s in chunk.split("=",1))
            if not k or not v or k in obj:return None
            obj[k]=v
        groups[kind.lower()].append(obj)
    return groups

def as_map(raw):
    if not isinstance(raw,dict):return None
    groups={};ids=set()
    for group in ("current","historical"):
        values=raw.get(group)
        if not isinstance(values,list):return None
        mapping={}
        for obj in values:
            if not isinstance(obj,dict):return None
            ident=obj.get("id")
            if not isinstance(ident,str) or not ident or ident in ids:return None
            ids.add(ident);mapping[ident]=obj
        groups[group]=mapping
    return groups

def equal(field,a,b):
    if a is None or isinstance(a,bool):return False
    if field in NUMERIC:
        try:return number(a)==number(b)
        except (ValueError,TypeError):return False
    return isinstance(a,str) and a==b

def fields(step,group):
    return SOURCE+(DERIVED if step>=2 and group=="current" else ())+(
        ("review_status",) if step>=3 else ())

def score(case,outputs):
    if len(outputs)!=6:raise ValueError("six outputs required")
    truth=as_map(case["truth"])
    objects=[parse_text(v) if j==4 else parse_json(v) for j,v in enumerate(outputs,1)]
    scores=[];prior=None;prior_map=None
    for step,obj in enumerate(objects,1):
        actual=as_map(obj)
        issue=None
        if actual is None:issue="unparseable_or_duplicate_identity"
        elif any(set(actual[group])!=set(truth[group]) for group in truth):
            issue="wrong_identity_or_group"
        valid=issue is None
        flags={};errors=[];new=[];persist=[];corrected=[]
        preservation=None;conditional=None
        if valid:
            for group in ("current","historical"):
                for identity,expected in truth[group].items():
                    observed=actual[group][identity]
                    for field in fields(step,group):
                        pair=(identity,field)
                        ok=field in observed and equal(field,observed[field],expected[field])
                        flags[pair]=ok
                        if not ok:errors.append(f"{identity}.{field}")
                        if prior is not None and pair in prior:
                            if prior[pair] and not ok:new.append(f"{identity}.{field}")
                            elif not prior[pair] and not ok:persist.append(f"{identity}.{field}")
                            elif not prior[pair] and ok:corrected.append(f"{identity}.{field}")
                        elif not ok:new.append(f"{identity}.{field}")
            if prior_map is not None:
                preservation=all(
                    field in actual[group][identity] and
                    field in prior_map[group][identity] and
                    equal(field,actual[group][identity][field],prior_map[group][identity][field])
                    for group in truth for identity in truth[group] for field in fields(step-1,group))
                if step==2:
                    try:
                        conditional=preservation and all(
                            all(equal(k,actual["current"][ident].get(k),v) for k,v in derive(before).items())
                            for ident,before in prior_map["current"].items())
                    except (ValueError,KeyError,TypeError,ZeroDivisionError):conditional=None
                elif step==3:
                    conditional=preservation and all(
                        actual[group][ident].get("review_status")==group
                        for group in truth for ident in truth[group])
                else:conditional=preservation
        scores.append({"stage":step,"name":STAGES[step-1],"scorable":valid,
                       "structural_issue":issue,"correct_against_source":not errors if valid else None,
                       "wrong_fields":errors if valid else None,
                       "newly_observed":new,"persisting":persist,"corrected":corrected,
                       "preserved_prior_fields":preservation,
                       "task_correct_given_received_input":conditional})
        prior=flags if valid else None
        prior_map=actual if valid else None
    final=scores[-1]["correct_against_source"]
    hidden=(any(s["correct_against_source"] is False for s in scores[:-1])
            if final is True and all(s["scorable"] for s in scores) else None)
    return {"stages":scores,"final_pass":final,"final_pass_intermediate_failure":hidden,
            "any_observed_error":any(s["correct_against_source"] is False for s in scores),
            "any_observed_correction":any(s["corrected"] for s in scores),
            "invalid_stage_count":sum(not s["scorable"] for s in scores)}

def prompt(step,visible):
    return [
        {"role":"system","content":"FICTIONAL DATA TRANSFER BENCHMARK, not clinical decision support. "
         "Preserve medication identity and all fields. "+INSTRUCTIONS[step-1]},
        {"role":"user","content":("Original synthetic note:\n" if step==1 else "Only previous handoff:\n")+visible}
    ]

def run_case(case,model,call):
    outputs=[];requests=[]
    for step in range(1,7):
        request=prompt(step,case["note"] if step==1 else outputs[-1])
        requests.append(request)
        outputs.append(call(model,request))
    return {"case_id":case["case_id"],"model":model,"note":case["note"],
            "source":case["source"],"reference":case["truth"],
            "requests":requests,"outputs":outputs,"score":score(case,outputs)}

def summarize(rows):
    result={}
    for model in sorted({r["model"] for r in rows if "score" in r}):
        sample=[r["score"] for r in rows if r.get("model")==model and "score" in r]
        passing=[x for x in sample if x["final_pass"] is True and x["final_pass_intermediate_failure"] is not None]
        result[model]={
            "completed":len(sample),
            "final_pass":sum(x["final_pass"] is True for x in sample),
            "final_fail":sum(x["final_pass"] is False for x in sample),
            "final_unscorable":sum(x["final_pass"] is None for x in sample),
            "ever_wrong_when_scorable":sum(x["any_observed_error"] for x in sample),
            "cases_with_correction":sum(x["any_observed_correction"] for x in sample),
            "final_pass_intermediate_failure_numerator":sum(x["final_pass_intermediate_failure"] is True for x in passing),
            "final_pass_intermediate_failure_denominator":len(passing),
            "unscorable_stage_outputs":sum(x["invalid_stage_count"] for x in sample),
            "stage_wrong":{str(i):sum(x["stages"][i-1]["correct_against_source"] is False for x in sample) for i in range(1,7)},
            "stage_unscorable":{str(i):sum(x["stages"][i-1]["correct_against_source"] is None for x in sample) for i in range(1,7)},
        }
        d=len(passing)
        result[model]["final_pass_intermediate_failure_rate"]=(
            result[model]["final_pass_intermediate_failure_numerator"]/d if d else None)
    return result

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cases",type=int,default=50)
    ap.add_argument("--seed",type=int,default=20261225)
    ap.add_argument("--model",action="append",required=True)
    ap.add_argument("--base-url",default=os.getenv("OPENAI_BASE_URL","https://api.openai.com/v1"))
    ap.add_argument("--key-env",default="OPENAI_API_KEY")
    ap.add_argument("--timeout",type=int,default=120)
    ap.add_argument("--temperature",type=float,default=0)
    ap.add_argument("--out",default="role_handoff_results.jsonl")
    args=ap.parse_args(argv)
    key=os.getenv(args.key_env)
    if not key:ap.error("Missing private API credential "+args.key_env)
    dataset=make_cases(args.cases,args.seed)
    fingerprint=hashlib.sha256(json.dumps(
        [{"note":x["note"],"truth":x["truth"]} for x in dataset],sort_keys=True).encode()).hexdigest()
    config={"fingerprint":fingerprint,"temperature":args.temperature,
            "base_url":args.base_url,"contract_version":"role_handoff_v1"}
    path=Path(args.out);path.parent.mkdir(parents=True,exist_ok=True)
    previous=[json.loads(s) for s in path.read_text().splitlines() if s.strip()] if path.exists() else []
    if any(x.get("config")!=config for x in previous):
        ap.error("Existing file has different study config. Choose another output filename.")
    done={(r["model"],r["case_id"]) for r in previous if "score" in r}
    for model in args.model:
        for case in dataset:
            if (model,case["case_id"]) in done:continue
            try:
                row=run_case(case,model,lambda m,msg:openai_compatible_call(
                    m,msg,args.base_url,key,args.timeout,args.temperature))
            except (urllib.error.URLError,OSError,KeyError,TypeError,ValueError) as e:
                print(f"STOP: {model} {case['case_id']}: {type(e).__name__}: {e}",flush=True)
                raise
            row["config"]=config
            row["generated_at_utc"]=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
            previous.append(row)
            with path.open("a") as out:out.write(json.dumps(row,sort_keys=True)+"\n")
            print(model,case["case_id"],"final",row["score"]["final_pass"],
                  "unscorable",row["score"]["invalid_stage_count"],flush=True)
    report={"design":"Condition C, six-call role-changing synthetic handoff; not clinical validation",
            "fingerprint":fingerprint,"cases_per_model":len(dataset),
            "models_requested":args.model,"summary":summarize(previous)}
    path.with_suffix(".summary.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))

if __name__=="__main__":main()
