"""R+C sensitivity under the original C6 bias and a separate reset retry stimulus."""
from pathlib import Path
import sys,json,hashlib,shutil
import numpy as np
sys.path.insert(0,'/home/ubuntu/svalbard-coord/scratch/v6/wrx01')
import cl6 as c
root=Path(__file__).resolve().parent
case=sys.argv[1]
src=root/'startup/new-rc'
out=root/'rc-sensitivity'/case
out.mkdir(parents=True)
info=json.loads((src/'startup.json').read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for name,h in info['inputs'].items():
    if name.endswith('.py'):continue
    assert sha(src/name)==h
    shutil.copy(src/name,out/name)
p=out/'tb.cir'
s=p.read_text()
if case=='v6-bias':
    target=c.CAL6['tt_2g4']['v']
    assert target==1.137
    assert all(l.startswith(('.ic ','VPRE ')) for l in s.splitlines() if '1.1427' in l)
    s=s.replace('1.1427','1.1370')
elif case=='reenable-2ps':
    old='VENR ensr 0 PWL(0 0 2n 0 2.1n 2.95)'
    assert s.count(old)==1
    s=s.replace(old,old[:-1]+' 10n 2.95 10.1n 0 15n 0 15.1n 2.95)')
else:raise ValueError(case)
assert s.count("tran 5p 45n 0 4p uic")==1
s=s.replace("tran 5p 45n 0 4p uic","tran 5p 45n 0 2p uic")
p.write_text(s)
c.f.ANALOG_IMAGE=info['image']
c.f.DOCKER_LIMITS=['--network','none','--cpus','1','--memory','6g','--memory-swap','6g','-e','OMP_NUM_THREADS=1']
c.f.ngspice(out,'tb.cir',timeout=5400)
d=np.loadtxt(out/'tran.txt')
t=d[:,0]
assert np.isfinite(d).all() and np.all(np.diff(t)>0) and abs(t[-1]-45e-9)<1e-13
assert np.diff(t).max()<2.01e-12
r=dict(case=case,base=sha(src/'startup.json'),deck=sha(p),wave=sha(out/'tran.txt'))
for name,col,threshold in [('ph0',9,1.475),('ckp0',11,1.65)]:
    y=d[:,col]
    up=t[1:][(y[:-1]<=threshold)&(y[1:]>threshold)]
    r[name]=dict(edges_ns=(up*1e9).tolist(),swing_V=np.ptp(y[t>20e-9]))
(out/'result.json').write_text(json.dumps(r,indent=2))
