"""Matched solver controls after a failed v8 CDR transient. Never accept partial runs."""
from pathlib import Path
import sys,json,hashlib,shutil
import numpy as np
sys.path.insert(0,'/home/ubuntu/svalbard-coord/scratch/v6/wrx01')
import cl6 as c
root=Path(__file__).resolve().parent
model,solver=sys.argv[1:]
assert model in ('old','new') and solver in ('gear','trap')
src=root/'startup'/f'{model}-rc'
out=root/'iterations'/f'{model}-{solver}'
out.mkdir(parents=True)
base=json.loads((root/'startup/new-rc/startup.json').read_text())
info=json.loads((root/'old-rc-recovery-inputs.json').read_text()) if model=='old' else base
assert info['image']==base['image']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for name,h in info['inputs'].items():
    if name.endswith('.py'):continue
    assert sha(src/name)==h
    if name!='pt_pll_ring.rc.spice':assert h==base['inputs'][name]
    shutil.copy(src/name,out/name)
deck=out/'tb.cir'
s=deck.read_text()
assert s.count('tran 5p 45n 0 4p uic')==1 and s.count('method=gear')==1
deck.write_text(s.replace('tran 5p 45n 0 4p uic','tran 5p 45n 0 2p uic').replace('method=gear','method='+solver))
assert solver=='gear' and sha(deck)==sha(root/'refine/new-rc/tb.cir')
deck.write_text(deck.read_text().replace('.options klu','.options klu itl4=100'))
files=[deck,*out.glob('*.spice'),Path(__file__)]
inputs={f.name:sha(f) for f in files}
r=dict(case=model+'-'+solver,inputs=inputs,image=base['image'])
(out/'inputs.json').write_text(json.dumps(r,indent=2))
c.f.ANALOG_IMAGE=base['image']
c.f.DOCKER_LIMITS=['--network','none','--cpus','1','--memory','6g','--memory-swap','6g','-e','OMP_NUM_THREADS=1']
c.f.ngspice(out,'tb.cir',timeout=21600)
assert inputs=={f.name:sha(f) for f in files}
d=np.loadtxt(out/'tran.txt')
t=d[:,0]
assert d.shape[1]==12 and np.isfinite(d).all() and np.all(np.diff(t)>0) and abs(t[-1]-45e-9)<1e-13 and np.diff(t).max()<2.01e-12
r['wave']=sha(out/'tran.txt')
for name,col,threshold in [('ph0',9,1.475),('ckp0',11,1.65)]:
    y=d[:,col]
    up=t[1:][(y[:-1]<=threshold)&(y[1:]>threshold)]
    r[name]=dict(edges_ns=(up*1e9).tolist(),swing_V=np.ptp(y[t>20e-9]),rises_after_20ns=int((up>20e-9).sum()))
(out/'result.json').write_text(json.dumps(r,indent=2))
