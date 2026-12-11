"""Diagnostic only. Substitute selected ground capacitors from the flattened ring."""
from pathlib import Path
import re, json, sys, shutil, hashlib
import numpy as np
sys.path.insert(0,'/home/ubuntu/svalbard-coord/scratch/v6/wrx01')
import cl6 as c

here=Path(__file__).resolve().parent
case=sys.argv[1]
assert case in ('VT','VH','both','reverse')
reverse=case=='reverse'
source=here/'startup'/('new-conly' if reverse else 'new-hier')
alt=here/'startup'/('new-hier' if reverse else 'new-conly')
work=here/'cap-control'/case
work.mkdir(parents=True)
base=json.loads((source/'startup.json').read_text())
c.f.ANALOG_IMAGE=base['image']
c.f.DOCKER_LIMITS=['--network','none','--cpus','1','--memory','6g','--memory-swap','6g','-e','OMP_NUM_THREADS=1']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for name,h in base['inputs'].items():
    if name.endswith('.py'):continue
    assert sha(source/name)==h
    shutil.copy(source/name,work/name)
paths=['model.spice','pt_pll_ring.conly.spice']
models=[work/paths[reverse],alt/paths[not reverse]]
s=models[0].read_text()
changes={}
for rail,names in [('VT',['XRING/VT','XRING.VT']),('VH',['XFT/VH','XRING.VH'])]:
    if case not in (rail,'both','reverse'):continue
    def value(idx):
        node=names[idx^reverse]
        content=models[idx].read_text()
        assert re.search(r'^X\d+ '+re.escape(node)+r' XRING[./]P0 XRING[./]N1 VDD pfet_03v3',content,re.M) if rail=='VH' else re.search(r'^X\d+ .*'+re.escape(node)+r' VSS nfet_03v3',content,re.M)
        line,=re.findall(r'^C\d+ '+re.escape(node)+r' VSS [\d.]+[fp]',content,re.M)
        return line
    a,b=value(0),value(1)
    changes[rail]=[a,b]
    s=s.replace(a,a.rsplit(' ',1)[0]+' '+b.split()[-1])
models[0].write_text(s)
c.f.ngspice(work,'tb.cir',timeout=3600)
d=np.loadtxt(work/'tran.txt')
t=d[:,0]
assert np.isfinite(d).all() and (np.diff(t)>0).all() and abs(t[-1]-45e-9)<1e-13
r=dict(case=case,changes=changes,hashes={p.name:sha(p) for p in [*models,work/'tb.cir',work/'tran.txt',Path(__file__)]})
for name,j,th in [('ph0',9,1.475),('ckp0',11,1.65)]:
 y=d[:,j]
 up=t[1:][(y[:-1]<=th)&(y[1:]>th)]
 r[name]=dict(edges_ns=(up*1e9).tolist(),swing_V=np.ptp(y[t>=20e-9]))
(work/'result.json').write_text(json.dumps(r,indent=2))
