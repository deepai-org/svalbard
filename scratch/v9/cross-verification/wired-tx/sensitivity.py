"""Keep the v9 TX device decks and clock grid fixed. Compare min SPEF and a diagnostic R scaling."""
from pathlib import Path
import json,sys,shutil,runpy,hashlib
import numpy as np
import txroutes
here=Path(__file__).resolve().parent
case=sys.argv[1]
assert case in ['min','width']
base=here/'tx-max'
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
for p,h in json.loads((base/'inputs.json').read_text())['inputs'].items():assert sha(p)==h
strict=here/'../../../memory-recovery/wired-c26a9a5c-independent.json'
model=json.loads(strict.read_text())
assert model['passed'] and model['candidate_def_sha256'].startswith('c26a9a5c')
spef=here/'../../killers/k4/wired/bootpath/spef'/('top_min.spef' if case=='min' else 'top_max.spef')
lines,totals=txroutes.build(spef)
factors={}
if case=='width':
    for pin,entry in totals.items():
        goal=model['metrics_v8_candidate']['TX_'+pin]['r_ohm'][1]
        factors[pin]=goal/entry['ohm']
        assert 0<factors[pin]<1
        entry['ohm']=goal
    for i,line in enumerate(lines):
        if line.startswith('Rtxroute'):
            label,a,b,r=line.split()
            pin,=[p for p in totals if p in a and p in b]
            lines[i]=f'{label} {a} {b} {float(r)*factors[pin]:.15g}'
def substitute(_):return lines,totals
txroutes.build=substitute
sys.path.insert(0,'/home/ubuntu/svalbard-coord/scratch/wired_tx/s16')
import chain16
original=chain16.tools.ngspice_host
def simulate(work,deck,**kwargs):
    work=Path(work)
    old=base/'runs/v9tt'/work.name
    for p in work.glob('*.spice'):assert sha(p)==sha(old/p.name)
    if work.name=='phase':
        assert sha(work/deck)==sha(old/deck)
        shutil.copyfile(old/'wave.txt',work/'wave.txt')
        return
    assert work.name=='data'
    path=work/deck
    opt='.option savecurrents=0\n'
    s=path.read_text()
    assert s.count(opt)==1
    path.write_text(s.replace(opt,''))
    def nonroute(p):return [l for l in p.read_text().splitlines() if not l.startswith(('Rtxroute','Ctxroute'))]
    assert nonroute(path)==nonroute(old/deck)
    assert lines==[l for l in path.read_text().splitlines() if l.startswith(('Rtxroute','Ctxroute'))]
    info=dict(case=case,factors=factors,deck=sha(path),parent=sha(old/deck),script=sha(__file__),strict=sha(strict),spef=sha(spef))
    (work/'control.json').write_text(json.dumps(info,indent=2))
    original(work,deck,**kwargs)
    data=np.loadtxt(work/'wave.txt')
    assert data.shape[1]==30 and np.isfinite(data).all() and (np.diff(data[:,0])>0).all()
    assert abs(data[-1,0]-301.965e-9)<1.1e-11
    assert sha(path)==info['deck'] and sha(strict)==info['strict'] and sha(spef)==info['spef']
chain16.tools.ngspice_host=simulate
# The base runner records the SPEF it reads. For width, name the linked maximum file explicitly.
if case=='width':
    target=spef.with_name('top_width.spef')
    # Use a local path alias in the driver without changing the boot-path evidence.
    src=(here/'run_tx.py').read_text()
    assert src.count("f'top_{corner}.spef'")==1
    exec(compile(src.replace("f'top_{corner}.spef'","'top_max.spef'"),str(here/'run_tx.py'),'exec'),dict(__file__=str(here/'run_tx.py')))
else:runpy.run_path(str(here/'run_tx.py'))
