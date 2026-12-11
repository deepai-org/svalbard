"""Diagnose ring startup. Modified device controls are circuit hypotheses only."""
import sys,shutil,json,re,hashlib
from pathlib import Path
import numpy as np
sys.path.insert(0,'/home/ubuntu/svalbard-coord/scratch/v6/wrx01')
import cl6 as c
root=Path(__file__).resolve().parent
case=sys.argv[1]
assert case in ('old','new','old-drop','new-add')
v=case.split('-')[0]
src=root/'startup'/f'{v}-rc'
out=root/'probe'/case
out.mkdir(parents=True)
base=json.loads((root/'startup/new-rc/startup.json').read_text())
c.f.ANALOG_IMAGE=base['image']
c.f.DOCKER_LIMITS=['--network','none','--cpus','1','--memory','6g','--memory-swap','6g','-e','OMP_NUM_THREADS=1']
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
model='pt_pll_ring.rc.spice'
for name in ('tb.cir','cdr.rcfix.spice','ptrim.ext.spice','slicer.ext.spice',model):
    if name==model:assert sha(src/name)==sha(root/v/'rcx'/name)
    else:assert sha(src/name)==base['inputs'][name]
    shutil.copy(src/name,out/name)
lines=(out/model).read_text().splitlines()
clamp,=[x for x in (root/'old/rcx'/model).read_text().splitlines() if x.startswith('X98 XRING.N1.t4 XRING.P1.t6 VSS.t553 VSS.t552 nfet_03v3 ')]
if case=='old-drop':
    lines.remove(clamp)
if case=='new-add':
    # Approximate the deleted device at the restore inverter gate taps. No new wire parasitics.
    extra='XDIAG XRING.N1.t5 XRING.P1.t6 VSS.t402 VSS.t401 '+' '.join(clamp.split()[5:])
    lines.insert(next(i for i,l in enumerate(lines) if l.lower().startswith('.ends')),extra)
if '-' in case:(out/model).write_text('\n'.join(lines)+'\n')
gates={}
for line in lines:
    if 'nfet_03v3' not in line or ' w=8u l=0.28u' not in line:continue
    node=line.split()[2]
    m=re.fullmatch(r'XRING\.([PN][0-3])\.t\d+',node)
    if m:
        assert m[1] not in gates
        gates[m[1]]=node
labels=[x+str(i) for i in range(4) for x in 'PN']
assert set(labels)==set(gates)
extra=' '.join('v(xpll.'+gates[k]+')' for k in labels)
deck=out/'tb.cir'
text=deck.read_text()
assert text.count('tran 5p 45n 0 4p uic')==1
text=text.replace('tran 5p 45n 0 4p uic','tran 5p 12n 0 4p uic')
text=re.sub(r'^(\.save .*|wrdata tran.txt .*)$',lambda m:m[1]+' '+extra,text,flags=re.M)
deck.write_text(text)
files=[*out.glob('*.spice'),deck,Path(__file__)]
hashes={f.name:sha(f) for f in files}
report=dict(case=case,labels=labels,gates=gates,inputs=hashes,image=c.f.ANALOG_IMAGE)
(out/'inputs.json').write_text(json.dumps(report,indent=2))
c.f.ngspice(out,'tb.cir',timeout=7200)
assert hashes=={f.name:sha(f) for f in files}
d=np.loadtxt(out/'tran.txt')
t=d[:,0]
assert d.shape[1]==20 and np.isfinite(d).all() and (np.diff(t)>0).all() and abs(t[-1]-12e-9)<1e-13
report.update(wave=sha(out/'tran.txt'))
for name,col,thr in [('ph0',9,1.475),('ckp0',11,1.65)]:
    y=d[:,col]
    report[name]=dict(edges_ns=(t[1:][(y[:-1]<=thr)&(y[1:]>thr)]*1e9).tolist(),swing_V=np.ptp(y[t>7e-9]))
for i in range(4):
    p,n=d[t>7e-9,12+2*i:14+2*i].T
    report[str(i)]=dict(mean_p=p.mean(),mean_n=n.mean(),diff_min=(p-n).min(),diff_max=(p-n).max())
(out/'result.json').write_text(json.dumps(report,indent=2))
