"""Bind each sensitivity deck to the nominal devices, independent width audit and raw waves."""
from pathlib import Path
import sys,subprocess,json,shutil
import numpy as np
from check_far import digest
from txroutes import build
case=sys.argv[1]
assert case in ('min','width')
target=Path('/tmp/v9b-publish-main/scratch/v9/cross-verification/wired-tx')
base=Path('tx-max/runs/v9tt')
root=Path('tx-'+case)
work=root/'runs/v9tt'
control=work/'data/control.json'
info=json.loads(control.read_text())
inputs=json.loads((root/'inputs.json').read_text())
for f,h in inputs['inputs'].items():assert digest(Path(f))==h
assert info['case']==case and info['script']==digest(Path('sensitivity.py'))
assert info['strict']==digest(Path('../../../memory-recovery/wired-c26a9a5c-independent.json'))
corner='min' if case=='min' else 'max'
sp,=[Path(f) for f in inputs['inputs'] if f.endswith('top_'+corner+'.spef')]
ind=json.loads((target/'width-audit/summary.json').read_text())['native']
assert digest(sp)==info['spef']
for phase in ['phase','data']:
    for f in (base/phase).glob('*.spice'):assert digest(f)==digest(work/phase/f.name)
for f in ['phase/tb.sp','phase/wave.txt']:assert digest(base/f)==digest(work/f)
deck=work/'data/tb.sp'
parent=base/'data/tb.sp'
assert digest(deck)==info['deck'] and digest(parent)==info['parent']
def split(p):
    lines=p.read_text().splitlines()
    return [[l for l in lines if l.startswith(('Rtxroute','Ctxroute'))==flag] for flag in [True,False]]
route,device=split(deck)
assert device==split(parent)[1]
ref,totals=build(sp)
for pin,row in totals.items():
    name='TX_'+pin
    assert np.isclose(row['ohm'],ind[corner]['nets'][name]['ohm'],rtol=1e-8)
    if case=='width':
        r=ind['sheet_ohm'][name]
        np.testing.assert_allclose(r/row['ohm'],info['factors'][pin],rtol=1e-8)
        np.testing.assert_allclose(inputs['routes'][pin]['ohm'],r,rtol=1e-8)
    else:assert row==inputs['routes'][pin] and not info['factors']
    assert row['pF']==inputs['routes'][pin]['pF']
for a,b in zip(route,ref,strict=True):
    if case=='min' or b.startswith('C'):assert a==b
    else:
        x,y=a.split(),b.split()
        assert x[:-1]==y[:-1] and x[0].startswith('R')
        pin,=[p for p in totals if p in x[1] and p in x[2]]
        assert abs(float(x[-1])/float(y[-1])-info['factors'][pin])<1e-12
print(case,len(route),'route elements checked',flush=True)
if '--deck-only' in sys.argv:sys.exit(0)
report=root/'results/v9tt.json'
paths={p:work/p/'wave.txt' for p in ['phase','data']}
waves={k:np.loadtxt(p) for k,p in paths.items()}
d=waves['data']
assert d.shape[1]==30 and np.isfinite(d).all() and np.all(np.diff(d[:,0])>0)
assert abs(d[-1,0]-301.965e-9)<1.1e-11
out=target/case
out.mkdir(exist_ok=True)
for p in [report,control,root/'inputs.json']:shutil.copyfile(p,out/p.name)
np.savez_compressed(out/'traces.npz',**waves)
with np.load(out/'traces.npz') as saved:
    for k,v in waves.items():assert np.array_equal(v,saved[k])
for check in ['check_far','check_prep']:
    result=subprocess.check_output([sys.executable,check+'.py',str(out)])
    print(json.loads(result))
    (out/(check+'.json')).write_bytes(result)
(out/'binding.json').write_text(json.dumps({str(p):digest(p) for p in [report,deck,work/'phase/tb.sp',root/'inputs.json',control,*paths.values(),out/'traces.npz']},indent=2))
