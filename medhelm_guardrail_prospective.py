"""Prospective new-case synthetic handoff comparison: final-only vs guarded.

FROZEN BEFORE MODEL OUTCOMES. No automatic paid model calls: --plan-only is
the default; --execute is explicit and requires an API key. This is an
EXPLORATORY prospective follow-up, not clinical validation or held-out evidence
for the already-revised guardrail (its design used the previous 50 cases).

Both arms start from the same new synthetic note and independently call the
same model at temperature zero six times. Arm order alternates by case.
- final_only: six original prompts; source-aware deterministic volume correction
  at stage 6 (same strong baseline as previous follow-up), accepting known
  unambiguous aliases. Invalid final ID/schema remains failure.
- guarded: after EACH model call, validate stage output without reference or
  source note beyond stage 1, repair unambiguous arithmetic/ID errors using
  ONLY the accepted immediately previous model output. On invalid output,
  retry the same stage at most once, with failure reason and prior IDs for
  stage 5, otherwise abort. It may take 6-12 calls, so compare both accuracy
  AND model-call/abstention cost rather than calling this matched-cost.

An attempted case with abort, malformed or wrong final counts as primary fail.
No cherry-picked cases; no unreported skipped/failed attempts.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
import urllib.error
from collections import Counter
from pathlib import Path

from role_handoff_pilot import make_cases, prompt, score
from multiturn_pilot import openai_compatible_call
from medhelm_handoff_guardrail import HandoffGuardrail, GuardrailRejection
from medhelm_intervention_comparison import safe_volume_patch
from handoff_detection_comparison import score_stage

DESIGN = "prospective_guarded_vs_strong_final_only_v1"
SEED = 20261226
N_CASES = 50
MODEL = "gpt-4o-mini"
TEMPERATURE = 0.0
ARMS = ("guarded","final_only")
MAX_RETRIES = 1
MAX_CALLS = N_CASES * (6+12)


def canonical_json(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False)


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def dataset():
    return make_cases(N_CASES, SEED)


def plan(model=MODEL,base_url="https://api.openai.com/v1"):
    cases=dataset()
    fingerprint=digest(canonical_json([
        {"case_id":c["case_id"],"note":c["note"],"truth":c["truth"]}
        for c in cases]))
    return {
        "design":DESIGN,"seed":SEED,"cases":N_CASES,
        "model":model,"temperature":TEMPERATURE,
        "base_url":base_url,"dataset_fingerprint":fingerprint,
        "primary":"case has correct AND scorable final handoff / all attempted cases; aborts are failures",
        "arms":list(ARMS),
        "nominal_model_calls":N_CASES*6*len(ARMS),
        "maximum_model_calls":MAX_CALLS,
        "warnings":[
            "Data are fictional; no clinical validity.",
            "Guardrail already designed after earlier 50-case analysis; not an independent conceptual holdout.",
            "Final-only uses independently provided source truth at final check; guardrail does not.",
            "Guarded arm can retry, so total model-call budgets differ; report cost and abstentions.",
            "Do not silently change cohort, model, endpoint, or retry policy after observing results.",
        ],
    }


def path_safety(output, events):
    if Path(output).resolve()==Path(events).resolve():
        raise ValueError("Output and event checkpoint paths must differ")


def load_events(path,experiment_id):
    found={}
    if not path.exists():
        return found
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        event=json.loads(line)
        if event.get("experiment_id")!=experiment_id:
            raise ValueError("Checkpoint belongs to a different design")
        key=(event.get("case_id"),event.get("arm"),event.get("stage"),event.get("attempt"))
        if key in found:
            raise ValueError("Duplicate model-call checkpoint event: "+str(key))
        if key[1] not in ARMS or key[2] not in range(1,7) or key[3] not in (1,2):
            raise ValueError("Invalid checkpoint stage or arm")
        if not isinstance(event.get("text"),str):
            raise ValueError("Checkpoint missing raw model text")
        found[key]=event
    return found


def retry_messages(stage, visible, reason, gate):
    messages=prompt(stage, visible)
    messages[0]["content"]+=(
        " Previous answer failed a deterministic handoff integrity gate. "
        "Regenerate only from the immediately preceding handoff. "
        "Ensure no missing or changed fields. Gate rejection: "+reason
    )
    if stage==5 and gate.last is not None:
        prior=gate.last["structured"]
        messages[0]["content"]+=(
            " Each JSON record must include id. Current IDs from previous "
            "accepted handoff: "+canonical_json([r["id"] for r in prior["current"]])+
            "; historical IDs: "+canonical_json([r["id"] for r in prior["historical"]])+
            ". Do not invent or omit records."
        )
    return messages


def run_arm(case, arm, *, call, api_key, base_url, timeout, event_file,
            cached, experiment_id, model=MODEL):
    outputs=[]
    attempts=[]
    gate=HandoffGuardrail() if arm=="guarded" else None
    aborted=False
    abort_reason=None
    for stage in range(1,7):
        visible=case["note"] if stage==1 else outputs[-1]
        retries=MAX_RETRIES if arm=="guarded" else 0
        accepted=False
        for index in range(retries+1):
            attempt=index+1
            messages=retry_messages(stage, visible, abort_reason, gate) if index else prompt(stage,visible)
            model_input=canonical_json(messages)
            key=(case["case_id"],arm,stage,attempt)
            if key in cached:
                event=cached[key]
                if event["input_sha256"]!=digest(model_input):
                    raise ValueError("Checkpoint model input mismatch for "+str(key))
                raw=event["text"]
            else:
                raw=call(model,messages,base_url,api_key,timeout,TEMPERATURE)
                if not isinstance(raw,str):
                    raise ValueError("Expected string model response")
                event={
                    "experiment_id":experiment_id,"case_id":case["case_id"],
                    "arm":arm,"stage":stage,"attempt":attempt,
                    "input_sha256":digest(model_input),"text":raw,
                    "recorded_at_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
                }
                with event_file.open("a") as handle:
                    handle.write(canonical_json(event)+"\n")
                cached[key]=event
            item={"stage":stage,"attempt":attempt,"raw_output_sha256":digest(raw),
                  "accepted":False}
            attempts.append(item)
            if gate is not None:
                try:
                    outgoing=gate.accept(stage,raw)
                except GuardrailRejection as exc:
                    abort_reason=str(exc)
                    item["rejection"]=abort_reason
                    continue
                item["repairs"]=gate.last["actions"]
            else:
                outgoing=raw
            item["accepted"]=True
            outputs.append(outgoing)
            accepted=True
            abort_reason=None
            break
        if not accepted:
            aborted=True
            break
    raw_final=outputs[-1] if len(outputs)==6 else None
    final_after_policy=raw_final
    final_patch=None
    if not aborted and arm=="final_only":
        final_after_policy,final_patch=safe_volume_patch(raw_final,case["source"],stage=6)
    final_status="aborted"
    strict_status=None
    final_fields=[]
    if not aborted:
        check=score_stage({"source":case["source"],"outputs":[None]*5+[final_after_policy]},6)
        final_status=check["status"]
        final_fields=check["errors"]
        strict_status=score({"truth":case["truth"]},outputs[:5]+[final_after_policy])["final_pass"]
    return {
        "arm":arm,"case_id":case["case_id"],
        "accepted_outputs":outputs,
        "attempts":attempts,
        "model_calls":len(attempts),"aborted":aborted,
        "abort_stage":len(outputs)+1 if aborted else None,
        "abort_reason":abort_reason,
        "final_raw":raw_final,"final_after_policy":final_after_policy,
        "final_patch":final_patch,
        "guard_events":gate.events if gate is not None else [],
        "status":final_status,"strict_final":strict_status,
        "wrong_final_fields":final_fields,
        "primary_success":final_status=="factually_correct",
    }


def summarize(rows):
    if len(rows)!=N_CASES:
        raise ValueError("Require all 50 cases for final summary")
    results={}
    for arm in ARMS:
        vals=[row["arms"][arm] for row in rows]
        statuses=Counter(v["status"] for v in vals)
        results[arm]={
            "correct_and_scorable":statuses["factually_correct"],
            "factually_wrong":statuses["factually_wrong"],
            "unscorable_schema":statuses["unscorable_schema"],
            "aborted":statuses["aborted"],
            "model_calls":sum(v["model_calls"] for v in vals),
            "retry_calls":sum(sum(x["attempt"]>1 for x in v["attempts"]) for v in vals),
            "rejected_attempts":sum(sum(not x["accepted"] for x in v["attempts"]) for v in vals),
            "deterministic_repair_events":sum(sum(e["event"]=="deterministic_repair" for e in v["guard_events"]) for v in vals),
        }
    g=[x["arms"]["guarded"]["primary_success"] for x in rows]
    f=[x["arms"]["final_only"]["primary_success"] for x in rows]
    return {
        "study":DESIGN,"cases":N_CASES,"primary":"correct and scorable of 50",
        "arms":results,
        "guarded_only":sum(x and not y for x,y in zip(g,f)),
        "final_only_only":sum(y and not x for x,y in zip(g,f)),
        "both_correct":sum(x and y for x,y in zip(g,f)),
        "neither_correct":sum(not x and not y for x,y in zip(g,f)),
        "warning":"Do not claim superiority solely from raw percentages; account for paired uncertainty, retries and aborts.",
    }


def run(*,base_url,api_key,timeout,out,checkpoint,call=openai_compatible_call,model=MODEL):
    path_safety(out,checkpoint)
    configuration=plan(model=model,base_url=base_url)
    if model!=MODEL:
        raise ValueError("Frozen model changed; refuse unrecorded substitution")
    experiment_id=digest(canonical_json(configuration))
    cached=load_events(checkpoint,experiment_id)
    allowed={(c["case_id"],a,s,n) for c in dataset() for a in ARMS
             for s in range(1,7) for n in (1,2) if a=="guarded" or n==1}
    if any(key not in allowed for key in cached):
        raise ValueError("Unexpected checkpoint case or retry")
    checkpoint.parent.mkdir(parents=True,exist_ok=True)
    output=[]
    for index,case in enumerate(dataset()):
        arms={}
        arm_order=ARMS if index%2==0 else tuple(reversed(ARMS))
        for arm in arm_order:
            arms[arm]=run_arm(
                case,arm,call=call,api_key=api_key,base_url=base_url,
                timeout=timeout,event_file=checkpoint,cached=cached,
                experiment_id=experiment_id,model=model,
            )
        output.append({
            "case_id":case["case_id"],"experiment_id":experiment_id,
            "dataset_fingerprint":configuration["dataset_fingerprint"],
            "source_truth":case["truth"],"arms":arms,
        })
        tmp=out.with_suffix(out.suffix+".partial")
        tmp.write_text("".join(canonical_json(row)+"\n" for row in output))
        tmp.replace(out)
        print(case["case_id"],arms["guarded"]["status"],
              arms["final_only"]["status"],flush=True)
    summary=summarize(output)
    summary.update({"experiment_id":experiment_id,
                    "dataset_fingerprint":configuration["dataset_fingerprint"]})
    out.with_suffix(".summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    return summary


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plan-only",action="store_true",help="No keys, calls or files; DEFAULT behavior")
    ap.add_argument("--execute",action="store_true",help="Opt into paid API calls")
    ap.add_argument("--out",default="medhelm_guardrail_prospective.jsonl")
    ap.add_argument("--checkpoint",default="medhelm_guardrail_prospective_checkpoints.jsonl")
    ap.add_argument("--base-url",default=os.getenv("OPENAI_BASE_URL","https://api.openai.com/v1"))
    ap.add_argument("--key-env",default="OPENAI_API_KEY")
    ap.add_argument("--timeout",type=int,default=300)
    args=ap.parse_args()
    if args.plan_only and args.execute:
        ap.error("Choose plan-only or execute, not both")
    details=plan(base_url=args.base_url)
    if not args.execute:
        print(json.dumps({"status":"OFFLINE_PLAN_ONLY_NO_CALLS",**details},indent=2))
        return
    if len({Path(args.out).resolve(),Path(args.checkpoint).resolve()})!=2:
        ap.error("Output and checkpoint must be separate")
    api_key=os.getenv(args.key_env)
    if not api_key:
        ap.error(f"Private API key {args.key_env} not set")
    print("PAID RUN:",details["nominal_model_calls"],"nominal calls;",
          details["maximum_model_calls"],"maximum including retries.",flush=True)
    print(json.dumps(run(base_url=args.base_url,api_key=api_key,timeout=args.timeout,
                         out=Path(args.out),checkpoint=Path(args.checkpoint)),indent=2))


if __name__=="__main__":
    main()
