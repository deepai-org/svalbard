"""Measure the v9 handover residual at the 450 ns vote boundary with the votes disabled."""
from pathlib import Path
import hashlib, json, sys
import numpy as np
sys.path.insert(0,'/home/ubuntu/svalbard-coord/scratch/v6/wrx01')
import cl6 as c

root=Path(__file__).resolve().parent
cal=root/'calibration'
inputs=json.loads((cal/'inputs.json').read_text())
for p,h in inputs['inputs'].items():
    assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h
c.RING=cal/'pll_ring_v9.spice'
c.H=root/'settled'
c.H.mkdir(exist_ok=False)
c.f.ANALOG_IMAGE=inputs['image']
c.f.DOCKER_LIMITS=['--network','none','--cpus','1','--memory','6g','--memory-swap','6g','-e','OMP_NUM_THREADS=1']
first=json.loads((cal/'runs/C6_tt_2g4/result.json').read_text())
name='v9_open_450ns'
# Estimate only the starting point from the old ring's early-to-settled shift.
# The final trim uses the measured v9 residual, not the estimate.
slope=c.V6['tt_2g4'][3]
shift=c.SET7['tt_2g4'][1]-c.CAL6['tt_2g4']['ppm']
v=round(first['vstart_cal'],4)-(first['f_prevote_err_ppm']+shift)/slope*1e-3
assert 0.9 < v < 1.4
k=dict(c.CASES['G7_tt_2g4_rp0'],T=525e-9,settle=250e-9,neg='open',vstart_cal=round(v,4))
c.CASES[name]=k
result=c.run(name)
work=c.H/'runs'/name
t=np.loadtxt(work/'tran.txt',usecols=0)
assert np.isfinite(t).all() and np.all(np.diff(t)>0) and abs(t[-1]-k['T'])<1e-12
assert not result.get('error') and result['tvote']==450e-9
residual=result['f_prevote_err_ppm']
trim=round(k['vstart_cal']-residual/slope*1e-3,4)
assert 0.9 < trim < 1.4
out=dict(vstart=k['vstart_cal'],measured_ppm=residual,trim=trim,slope_ppm_per_mV=slope,
         hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in
                 [work/'tb.cir',work/'result.json',work/'tran.txt',c.RING,cal/'inputs.json']})
(c.H/'trim.json').write_text(json.dumps(out,indent=2))
