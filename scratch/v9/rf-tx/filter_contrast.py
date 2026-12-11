"""Hold the 16 ns carrier table fixed while switching the I/Q route loads."""
from pathlib import Path
from types import SimpleNamespace
import functools
import hashlib
import json
import math
import sys

here=Path(__file__).resolve().parent
ref=here.parents[1]/'v8/rf-chain'
sys.path.insert(0,str(ref))
import tx_metrics as tx

tx.fundamental=functools.lru_cache(None)(tx.fundamental)
base=json.loads((here/'baseline-replay.json').read_text())
filters=here/'filter-codes'
candidate=Path(sys.argv[1]) if len(sys.argv)>1 else None
tables={'v8':ref/'tx-settling'}
if candidate:
    tables['v9']=candidate/'packet'
sources={}


def record(p):
    sources[str(p.relative_to(here.parents[1])) if p.is_relative_to(here.parents[1]) else p.name]=hashlib.sha256(p.read_bytes()).hexdigest()


def equivalent(a,b):
    if a.keys()!=b.keys():return False
    return all(math.isclose(a[k],b[k],rel_tol=1e-10,abs_tol=1e-10) for k in a)


def run(carrier,path):
    args=SimpleNamespace(dir=carrier,dac_i=ref/'dac/released-dac-i.json',dac_q=ref/'dac/released-dac-q.json',
                         levels=base['vin_V'],calibrate_iq=True,filters=path,rms=[.50])
    for p in (args.dac_i,args.dac_q,path/'bbfilter_i.dat',path/'bbfilter_q.dat'):
        record(p)
    result,=tx.evaluate(args)['cases']
    return result


record(Path(tx.__file__))
record(Path(tx.mod.__file__))
record(here/'baseline-replay.json')
rows={}
for version,carrier in tables.items():
    for arm in ['in','qp','qn']+['tx-1.0' if n==1 else f'tx-{n:g}' for n in base['vin_V']]:
        path=carrier/(arm+'.dat')
        record(path if path.exists() else carrier/(arm+'.dat.gz'))
    rows[version]={}
    for code in (0,1,2,3,7,15):
        group='v9b-filter-code2' if code==2 else 'v9b-filter-codes'
        row={}
        for label,folder in [('v8',filters/'measured'),('v9',filters/'ground-link/candidate-filters')]:
            case=run(carrier,folder/group/str(code))
            if version=='v8' and label=='v8' and code==0:
                assert equivalent(case,base['cases'][0])
            if version=='v9':
                output='routed-command' if label=='v9' else 'fixed-command'
                assert equivalent(case,json.loads((candidate/output/f'code-{code}.json').read_text())['cases'][0])
            row[label]=case
        rows[version][code]=row
print(json.dumps(dict(by_carrier_then_code_then_filter_load=rows,sha256=sources),indent=2,allow_nan=False))
