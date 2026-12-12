"""Authored synthetic engineering demonstration; no patients or model predictions."""
import copy,json,pathlib
from decimal import Decimal,InvalidOperation
from fractions import Fraction
D=pathlib.Path(__file__).resolve().parent
FIELDS={'drug','amount','unit','concentration_mg_ml','volume_ml','route','frequency'}

def verify(source,row):
 """Direct control: current emitted record and original source only; no future/labels."""
 if not isinstance(row,dict) or set(row)!=FIELDS:return ['schema_or_missing_field']
 errors=[]
 for k in ['drug','route','frequency']:
  if row[k]!=source[k]:errors.append(k)
 try:
  scale={'mg':Decimal(1),'g':Decimal(1000),'mcg':Decimal('0.001')}
  dose=Decimal(str(row['amount']))*scale[row['unit']]
  intended=Decimal(str(source['amount']))*scale[source['unit']]
  conc=Decimal(str(row['concentration_mg_ml']));volume=Decimal(str(row['volume_ml']))
  if not all(v.is_finite() and v>0 for v in [dose,intended,conc,volume]):return errors+['invalid_number']
  if dose!=intended:errors.append('source_dose')
  if conc!=Decimal(str(source['concentration_mg_ml'])):errors.append('source_concentration')
  if dose!=conc*volume:errors.append('arithmetic')
 except (KeyError,ValueError,InvalidOperation,TypeError):errors.append('invalid_number_or_unit')
 return errors

def oracle(source,row):
 """Separate rational-arithmetic reference, not verifier reuse."""
 if not isinstance(row,dict) or set(row)!=FIELDS:return True
 try:
  scales={'g':Fraction(1000),'mg':Fraction(1),'mcg':Fraction(1,1000)}
  s=Fraction(source['amount'])*scales[source['unit']];d=Fraction(row['amount'])*scales[row['unit']]
  c=Fraction(row['concentration_mg_ml']);v=Fraction(row['volume_ml'])
  return (any(row[k]!=source[k] for k in ('drug','route','frequency','concentration_mg_ml')) or d!=s or d!=c*v or min(d,c,v)<=0)
 except (KeyError,ValueError,TypeError,ZeroDivisionError):return True

def cases():
 out=[]
 for i in range(20):
  source=dict(drug=f'SIM-{i+1:02d}',amount=str(100+20*i),unit='mg',concentration_mg_ml='20',volume_ml=str(5+i),route='simulation_only',frequency='once_per_simulated_cycle')
  stages=[copy.deepcopy(source) for _ in range(3)]
  category='clean'
  if i>=10:
   category=['drug','unit','quantity','arithmetic','omission'][(i-10)%5]
   for t in ([0] if i<15 else [0,1,2]):
    row=stages[t]
    if category=='drug':row['drug']='SIM-OTHER'
    if category=='unit':row['unit']='g'
    if category=='quantity':row['amount']=str(int(row['amount'])+20);row['volume_ml']=str(int(row['volume_ml'])+1)
    if category=='arithmetic':row['volume_ml']=str(int(row['volume_ml'])+1)
    if category=='omission':del row['unit']
  elif i%2==0:
   for row in stages:row['amount']=str(Decimal(row['amount'])/1000);row['unit']='g'
  out.append(dict(id=f'demo-{i:02d}',source=source,stages=stages,fixture_category=category,provenance='authored_injected_fixture_not_model_output'))
 return out

def score(source,stages):
 if not isinstance(stages,list) or len(stages)!=3:raise ValueError('Exactly three ordered stages required')
 truth=[oracle(source,row) for row in stages];alarms=[bool(verify(source,row)) for row in stages]
 first_wrong=next((i for i,v in enumerate(truth) if v),None);first_alarm=next((i for i,v in enumerate(alarms) if v),None)
 return dict(any_stage_error=any(truth),final_error=truth[-1],early_error=any(truth[:-1]),early_catch=any(a and e for a,e in zip(alarms[:-1],truth[:-1])),source_aware_alarm=any(alarms),final_only_alarm=alarms[-1],false_alarm=any(a and not e for a,e in zip(alarms,truth)),first_error_stage=first_wrong,first_alert_stage=first_alarm,recovered=any(truth[:-1]) and not truth[-1])

def main():
 rows=cases();results=[dict(id=r['id'],**score(r['source'],r['stages'])) for r in rows]
 report=dict(status='ENGINEERING_FIXTURES_ONLY',cases=len(rows),model_calls=0,independently_reviewed=False,internal_monitor='NOT_RUN_no_task_calibrated_checkpoint',reserved_data_accessed=False,methods={})
 errors=sum(r['any_stage_error'] for r in results);clean=len(rows)-errors
 for field in ['final_only_alarm','source_aware_alarm']:
  report['methods'][field]=dict(caught=sum(r[field] and r['any_stage_error'] for r in results),errors=errors,detection_rate=sum(r[field] and r['any_stage_error'] for r in results)/errors,false_alarm_cases=sum(r[field] and not r['any_stage_error'] for r in results),clean_cases=clean)
 report['recovered_error_trajectories']=sum(r['recovered'] for r in results)
 report['limitations']='Injected cases verify scoring only. Not natural error sensitivity, clinical benefit, low-FPR validation, or superiority over direct checking. Twenty cases cannot establish a sub5percent FPR.'
 (D/'fixtures.json').write_text(json.dumps(rows,indent=2)+'\n');(D/'results.json').write_text(json.dumps(dict(report=report,per_case=results),indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
