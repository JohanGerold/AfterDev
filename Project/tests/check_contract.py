"""Run with Python 3.10+ and jsonschema 4.18+ from the kit root. No network calls."""
from pathlib import Path
from datetime import datetime
import json, copy, sys
from jsonschema import Draft202012Validator, FormatChecker, ValidationError
root=Path(__file__).resolve().parents[1]
def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))
schema=read(root/'contracts/pair.schema.json')
Draft202012Validator.check_schema(schema)
validator=Draft202012Validator(schema,format_checker=FormatChecker())
def require(ok,why):
    if not ok: raise ValueError(why)
def validate(record):
    validator.validate(record)
    datetime.fromisoformat(record['startedUtc'].replace('Z','+00:00'))
    a,b=record['baseline'],record['clientOnly']
    for key in ('correlationId','profileDigest'):
        require(a[key]!=b[key],f'Profiles must have distinct {key}')
    for obs in a,b:
        require(obs['observerHealthy'] or obs['outcome']=='BLOCKED','Unavailable observer must block the check')
    outcomes=(a['outcome'],b['outcome'])
    expected={('PASS','PASS'):'BOTH_PASS',('PASS','FAIL'):'CLIENT_GAP',('FAIL','PASS'):'REVERSE_GAP',('FAIL','FAIL'):'BOTH_FAIL'}.get(outcomes,'INCONCLUSIVE')
    require(expected==record['comparison'],f'Expected {expected}')
    return outcomes
def test_examples():
    cases=[read(p) for p in sorted((root/'examples').glob('*.json'))]
    require(len(cases)==9 and len({validate(r) for r in cases})==9,'Need all nine ordered pairs')
    require(all(r['mode']=='simulation' for r in cases),'Examples must be synthetic')
    def mutate(field,value):
        m=copy.deepcopy(cases[0])
        node=m
        for key in field[:-1]: node=node[key]
        node[field[-1]]=value
        try: validate(m)
        except (ValidationError,ValueError): return
        raise ValueError('Invalid example accepted '+str(field))
    mutations=[(['schemaVersion'],'2.0'),(['comparison'],'CLIENT_GAP'),(['baseline','observerHealthy'],False),(['windowSeconds'],0),(['baseline','evidenceIds'],[]),(['clientOnly','correlationId'],cases[0]['baseline']['correlationId']),(['clientOnly','profileDigest'],cases[0]['baseline']['profileDigest']),(['extra'],True),(['startedUtc'],'badZ'),(['artifact'],'not-a-digest')]
    for field,value in mutations: mutate(field,value)
    print('9 simulated pairs accepted, 10 deliberately invalid variants rejected.')
if __name__=='__main__':
    if len(sys.argv)==1: test_examples()
    for item in sys.argv[1:]:
        print(item, validate(read(Path(item))), 'Format and decision consistency only.')
