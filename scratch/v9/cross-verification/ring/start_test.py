from pathlib import Path
import sys,json,hashlib,shutil,re
import numpy as np
sys.path.insert(0,'/home/ubuntu/svalbard-coord/scratch/v6/wrx01')
import cl6 as c
root=Path(__file__).resolve().parent
inputs=json.loads((root/'calibration/inputs.json').read_text())
c.f.ANALOG_IMAGE=inputs['image']
c.f.DOCKER_LIMITS=['--network','none','--cpus','1','--memory','6g','--memory-swap','6g','-e','OMP_NUM_THREADS=1']
v,mode=sys.argv[1:]
case='C6_tt_2g4'
work=root/'startup'/f'{v}-{mode}'
work.mkdir(parents=True)
k=inputs['config']
if mode=='hier':
    c.RING=work/'model.spice'
    c.RING.write_text((root/v/'ring.spice').read_text().replace('m1_4248_42094#','a_4186_42096#'))
else:
    c.RING=root/v/'rcx'/f'pt_pll_ring.{mode}.spice'
c.H=work
(work/'runs'/case).mkdir(parents=True)
for src in (c.RING,c.CDR,c.PTRIM,c.SLICER):
    if src.parent!=work:shutil.copy(src,work/src.name)
deck,meta=c.build(case,k)
assert 'tran 5p 3e-07 0 4p uic' in deck
deck=deck.replace('tran 5p 3e-07 0 4p uic','tran 5p 45n 0 4p uic')
assert 'v(xpll.a_4186_42096' in deck
(work/'tb.cir').write_text(deck)
files=[work/'tb.cir',work/c.RING.name,work/c.CDR.name,work/c.PTRIM.name,work/c.SLICER.name,Path(__file__)]
def hashes():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
h=hashes()
c.f.ngspice(work,'tb.cir',timeout=5400)
assert h==hashes()
d=np.loadtxt(work/'tran.txt')
t=d[:,0]
assert np.isfinite(d).all() and abs(t[-1]-45e-9)<1e-13 and (np.diff(t)>0).all()
r=dict(model=v,view=mode,inputs=h,image=c.f.ANALOG_IMAGE)
for name,col,th in [('ph0',9,1.475),('ckp0',11,1.65)]:
 y=d[:,col]; up=t[1:][(y[1:]>th)&(y[:-1]<=th)]
 good=up[up>10e-9]
 r[name]=dict(edges_ns=(up*1e9).tolist(),swing_V=float(np.ptp(y[t>20e-9])),frequency_MHz=1e-6/np.mean(np.diff(good)) if len(good)>3 else None)
(work/'startup.json').write_text(json.dumps(r,indent=2))
