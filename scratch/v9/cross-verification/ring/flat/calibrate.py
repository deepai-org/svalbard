"""Measure the v9 ring's pre-vote frequency using the original 2.4 Gb/s CDR calibration bench."""
import hashlib,json,sys,re,os
from pathlib import Path
import numpy as np
root=Path('/home/ubuntu/svalbard-coord/scratch/v6')
sys.path.insert(0,str(root/'wrx01'))
import cl6 as c
here=Path(__file__).resolve().parent
c.H=here/'calibration'
c.H.mkdir(exist_ok=False)
c.f.ANALOG_IMAGE='sha256:490e0fc74972de2e995f1fd70e4ae3ed7f4a7457e1d922a999e270d7ec0460d7'
c.f.DOCKER_LIMITS=['--network','none','--cpus','1','--memory','6g','--memory-swap','6g','-e','OMP_NUM_THREADS=1']
s=(here.parent/'new/rcx/pt_pll_ring.conly.spice').read_text()
assert hashlib.sha256(s.encode()).hexdigest()=='5b3d7e23cb9584b33690bdf370349fefebf020db9131cff42404f391619d9c5f'
assert 'ATB_VCTRL a_4186_42096# VSS ppolyf_u_1k' in s
c.RING=c.H/'pll_ring_v9.spice'
c.RING.write_text(s)
case='C6_tt_2g4'
k=c.CASES[case]
k['vstart_cal']=c.CASES['G7_tt_2g4_rp0']['vstart_cal']
work=c.H/'runs'/case
inputs=[Path(c.__file__),c.RING,c.CDR,c.PTRIM,c.SLICER,here.parent/'new/rcx/pt_pll_ring.conly.spice',here.parent/'new/ring.gds',Path(__file__)]
def hashes():return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
before=hashes()
(c.H/'inputs.json').write_text(json.dumps(dict(inputs=before,config=k,image=c.f.ANALOG_IMAGE),indent=2))
r=c.run(case)
assert before==hashes() and r.get('f_prevote_err_ppm') is not None and not r.get('error')
t=np.loadtxt(work/'tran.txt',usecols=0)
assert np.isfinite(t).all() and np.all(np.diff(t)>0) and abs(t[-1]-k['T'])<1e-12
