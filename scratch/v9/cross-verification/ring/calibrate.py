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
s=(here/'new/ring.spice').read_text()
node,=re.findall(r'^X\d+ ATB_VCTRL (\S+) VSS ppolyf_u_1k r_width=1u r_length=20u$',s,re.M)
assert node=='m1_4248_42094#' and 'a_4186_42096#' not in s
# cl6 precharges this internal RC node by its previous Magic alias.
c.RING=c.H/'pll_ring_v9.spice'
c.RING.write_text(s.replace(node,'a_4186_42096#'))
assert c.RING.read_text().replace('a_4186_42096#',node)==s
case='C6_tt_2g4'
k=c.CASES[case]
k['vstart_cal']=c.CASES['G7_tt_2g4_rp0']['vstart_cal']
work=c.H/'runs'/case
inputs=[Path(c.__file__),c.RING,c.CDR,c.PTRIM,c.SLICER,here/'new/ring.spice',here/'new/ring.gds',Path(__file__)]
def hashes():return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
before=hashes()
(c.H/'inputs.json').write_text(json.dumps(dict(inputs=before,config=k,image=c.f.ANALOG_IMAGE),indent=2))
r=c.run(case)
assert before==hashes() and r.get('f_prevote_err_ppm') is not None and not r.get('error')
t=np.loadtxt(work/'tran.txt',usecols=0)
assert np.isfinite(t).all() and np.all(np.diff(t)>0) and abs(t[-1]-k['T'])<1e-12
