"""Repeat the same 45 ns startup with only max timestep changed."""
from pathlib import Path
import hashlib, json, shutil, sys
import numpy as np
sys.path.insert(0,'/home/ubuntu/svalbard-coord/scratch/v6/wrx01')
import cl6 as c

root=Path(__file__).resolve().parent
case=sys.argv[1]
assert case in ('new-hier','new-conly','old-hier','old-conly','new-rc','old-rc')
original=root/'startup'/case
base=json.loads((original/'startup.json').read_text())
c.f.ANALOG_IMAGE=base['image']
c.f.DOCKER_LIMITS=['--network','none','--cpus','1','--memory','6g','--memory-swap','6g','-e','OMP_NUM_THREADS=1']
work=root/'refine'/case
work.mkdir(parents=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for f,h in base['inputs'].items():
    if f.endswith('.py'):continue
    assert sha(original/f)==h
    shutil.copy(original/f,work/f)
deck=work/'tb.cir'
s=deck.read_text()
assert s.count('tran 5p 45n 0 4p uic')==1
deck.write_text(s.replace('tran 5p 45n 0 4p uic','tran 5p 45n 0 2p uic'))
c.f.ngspice(work,'tb.cir',timeout=5400)
d=np.loadtxt(work/'tran.txt')
t=d[:,0]
assert d.shape[1]==12 and np.isfinite(d).all() and abs(t[-1]-45e-9)<1e-13 and (np.diff(t)>0).all()
assert np.diff(t).max()<2.01e-12
r=dict(case=case,base=sha(original/'startup.json'),deck=sha(deck),wave=sha(work/'tran.txt'))
for name,col,th in [('ph0',9,1.475),('ckp0',11,1.65)]:
 y=d[:,col]; up=t[1:][(y[1:]>th)&(y[:-1]<=th)]
 good=up[up>20e-9]
 r[name]=dict(edges_ns=(up*1e9).tolist(),swing_V=float(np.ptp(y[t>20e-9])),frequency_MHz=1e-6/np.mean(np.diff(good)) if len(good)>3 else None)
(work/'refined.json').write_text(json.dumps(r,indent=2))
