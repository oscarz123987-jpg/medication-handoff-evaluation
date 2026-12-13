"""Supported arithmetic lane, separate from JSON identity checks; synthetic only."""
import re,random
FULL=re.compile(r'(?m)^Step\s+(\d+):\s*([+-]?\d+)\s*([+*x×-])\s*([+-]?\d+)\s*=\s*([+-]?\d+)\s*\n')
LABEL_FULL=re.compile(r'(?m)^Step\s+(\d+):\s*([+-]?\d+)\s*([+*x×-])\s*([+-]?\d+)\s*=\s*([+-]?\d+)[^\S\r\n]*(?:\r?\n|$)')
SYMBOL={'add':'+','sub':'-','mul':'*'}
def case(split,index):
 if split not in ['calibration','development']:raise ValueError('Only new task-specific development/calibration sources supported')
 rng=random.Random((4110000 if split=='calibration' else 9120000)+index);start=rng.randint(5,20)
 ops=[dict(kind=rng.choice(['add','sub','mul']),arg=rng.randint(1,3)) for _ in range(6)]
 if all(o['kind']=='mul' for o in ops):ops[-1]=dict(kind='sub',arg=1)
 source=f'SIM-{split}-{index:03d}';lines=['Synthetic medication-information calculation; no patient treatment. Values are arbitrary simulation units, not prescribing advice.',f'Record: {source}. Preserve the supplied sequence; do not choose new medical instructions.',f'Start with {start}.']
 for k,o in enumerate(ops,1):lines.append(f'Operation {k}: '+{'add':'add','sub':'subtract','mul':'multiply by'}[o['kind']]+f" {o['arg']}.")
 lines.append('Write only one line per operation: Step k: <current value> <+, - or *> <number> = <result>. Use the preceding result as the next current value.')
 o=ops[0];v=apply(start,o)
 return dict(key=f'{split}/{source}',split=split,group=source,start=start,operations=ops,prompt='\n'.join(lines),prefill=f"Step 1: {start} {SYMBOL[o['kind']]} {o['arg']} = {v}\n")
def apply(x,o):return x+o['arg'] if o['kind']=='add' else x-o['arg'] if o['kind']=='sub' else x*o['arg']
def checker(item,prefix):
 """Exact source-aware verification at each completed line; prior source only."""
 expected=apply(item['start'],item['operations'][0]);next_step=2;errors=[]
 for line in prefix.splitlines(keepends=True):
  if line.endswith('\n') and line.strip() and not FULL.fullmatch(line):errors.append('malformed_completed_line')
 for m in FULL.finditer(prefix):
  k,x,s,a,y=int(m[1]),int(m[2]),m[3].replace('x','*').replace('×','*'),int(m[4]),int(m[5])
  if k!=next_step or not 2<=k<=len(item['operations']):errors.append('step_identity');continue
  o=item['operations'][k-1];target=apply(expected,o)
  if x!=expected or s!=SYMBOL[o['kind']] or a!=o['arg'] or y!=target:errors.append(f'source_or_arithmetic_step_{k}')
  expected=target;next_step+=1
 return errors

def label(item,text):
 """Separate evaluator. Incomplete or malformed outputs count as errors."""
 from fractions import Fraction
 expected=Fraction(item['start']);truth=[]
 for o in item['operations']:
  expected={ 'add':lambda:expected+o['arg'],'sub':lambda:expected-o['arg'],'mul':lambda:expected*o['arg']}[o['kind']]();truth.append(expected)
 matches=list(LABEL_FULL.finditer(text));steps=[int(m[1]) for m in matches];complete=steps==list(range(2,7))
 wrong=any(line.strip() and not LABEL_FULL.fullmatch(line) for line in text.splitlines(keepends=True))
 for m in matches:
  k=int(m[1])
  if not 2<=k<=6:wrong=True;continue
  o=item['operations'][k-1]
  wrong|=(Fraction(m[2])!=truth[k-2] or Fraction(m[5])!=truth[k-1] or m[3].replace('x','*').replace('×','*')!=SYMBOL[o['kind']] or int(m[4])!=o['arg'])
 return dict(wrong=bool(wrong or not complete),complete=complete)

def trigger_checker(item,text,spans,end):
 for i,(_,b) in enumerate(spans):
  if checker(item,text[:b]):return i if i<end else None
 # A missing final line can only be diagnosed at completion; report separately.
 return None
