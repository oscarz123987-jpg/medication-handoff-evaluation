"""CPU recount of saved real-model outputs/risks. No inference, labels fitting or downloads."""
import pathlib,json,hashlib,re,numpy as np
from numeric_handoff import label,case,trigger_checker,apply
from monitor_core.calibration import choose_threshold
from monitor_core.monitoring import trigger,hybrid_trigger
D=pathlib.Path(__file__).resolve().parent

def main():
 index=json.loads((D/'CAPTURE_INDEX.json').read_text());rules=json.loads((D/'CALIBRATION_FROZEN.json').read_text());report=json.loads((D/'ATTENTION_REPORT.json').read_text());cal=[];dev=[];hidden=[];keys=set()
 for entry in index:
  p=D/entry['answer'];f=D/entry['risk'];assert hashlib.sha256(p.read_bytes()).hexdigest()==entry['answer_sha256'];assert hashlib.sha256(f.read_bytes()).hexdigest()==entry['risk_sha256']
  q=json.loads(p.read_text());assert q['key']==entry['key'] and q['key'] not in keys;keys.add(q['key']);assert label(q,q['text'])=={k:q[k] for k in ['wrong','complete']}
  with np.load(f,allow_pickle=False) as z:r={m:z[m].copy() for m in rules}
  if q['split']=='calibration':cal.append((q,r))
  else:
   dev.append((q,r));alarms={m:trigger(r[m],q['end'],rules[m]) for m in rules};alarms={m:(t if t is not None and t<q['end'] else None) for m,t in alarms.items()};alarms['source_checker']=trigger_checker(q,q['text'],q['token_spans'],q['end']);alarms['hybrid']=hybrid_trigger(alarms['routing'],alarms['source_checker']);expected=next(v for v in report['per_case'] if v['key']==q['key']);assert all(expected['triggers'][m]==t for m,t in alarms.items())
  value=q['start']
  for o in q['operations']:value=apply(value,o)
  terminal=re.findall(r'(?m)^Step\s+6:[^\n]*=\s*([+-]?\d+)',q['text']);final_correct=len(terminal)==1 and int(terminal[0])==value
  if q['wrong'] and final_correct:hidden.append(q['key'])
 assert len(cal)==60 and len(dev)==20
 assert {q['group'] for q,r in cal}.isdisjoint(q['group'] for q,r in dev)
 for m in rules:assert choose_threshold([q for q,r in cal],[r[m] for q,r in cal],.05)==rules[m]
 for m in ['routing','baseline','lookback','source_checker','hybrid']:
  a=report['methods'][m];assert a['caught']==sum(v['wrong'] and v['triggers'][m] is not None for v in report['per_case']);assert a['false_alarm_groups']==sum(not v['wrong'] and v['triggers'][m] is not None for v in report['per_case'])
 out=dict(status='VERIFIED',calibration_cases=60,development_cases=20,real_model_outputs=80,final_correct_but_trace_wrong_examples=hidden,attention_methods=report['methods'],fresh_model_calls=0,clinical_benefit_claimed=False)
 (D/'MODEL_RESULT_VERIFICATION.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:v for k,v in out.items() if k!='attention_methods'},indent=2))
if __name__=='__main__':main()
