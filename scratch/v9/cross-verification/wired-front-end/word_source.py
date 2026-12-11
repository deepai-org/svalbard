"""Diagnostic TX replay anchored to WORD_CLK40 after the edge-counting prep failed."""
import sys,json,hashlib
from pathlib import Path
import numpy as np
import route_fe
here=Path(__file__).resolve().parent
root=Path('/home/ubuntu/svalbard-coord/scratch/v6/firstlight-wired')
sys.path[:0]=[str(root),str(here.parent/'tx')]
import fl6,check_far
base=here.parent/'tx/tx-max'
tx=base/'runs/v9tt'
source=here/'source-word'
source.mkdir()
files=[tx/'data/wave.txt',tx/'phase/wave.txt',base/'results/v9tt.json',base/'inputs.json',root/'fl6.py',Path(__file__),Path(check_far.__file__)]
hashes={str(p):check_far.digest(p) for p in files}
for p,h in json.loads((base/'inputs.json').read_text())['inputs'].items():assert check_far.digest(Path(p))==h
d=np.loadtxt(files[0])
rate=check_far.phase(np.loadtxt(files[1]))
far=check_far.score(d,rate)
reported=json.loads(files[2].read_text())['far']
assert all(reported[k]==value for k,value in far.items())
t=d[:,0];run=check_far.rising(t,d[:,9])[0]
words=check_far.rising(t,d[:,2])
edges=words[words>run+80/rate][2:-1]
count=40*(len(edges)-1)
assert count==400 and fl6.NPER==381 and fl6.OS==64
v=d[:,7]-d[:,8]
mid=np.percentile(v[(t>edges[0])&(t<edges[-1])],[1,99]).mean()
def clock(bits):return np.interp(bits/40,np.arange(len(edges)),edges)
ref=check_far.patterns(count)
def test(i):
    samples=np.interp(clock(np.arange(count)+i/64),t,v)-mid
    mismatch=np.count_nonzero(ref!=(samples>0),axis=1)
    return int(mismatch.min()),-float(abs(samples).min()),i,int(mismatch.argmin())
errors,neg_margin,index,rotation=min(test(i) for i in range(64))
assert errors==0 and rotation<127
ui=(edges[-1]-edges[0])/count
# Keep the first 381 symbols, including all analog transients. Never substitute hard decisions.
tg=clock((np.arange(381*64)+index)/64)
H=fl6.minphase(fl6.chan_mag(np.fft.fftfreq(len(tg),d=ui/64),10.))
waves=[2*np.fft.ifft(np.fft.fft(np.interp(tg,t,d[:,j]))*H).real for j in [7,8]]
seam=1e3*abs(np.diff(np.interp(clock(np.array([0,381])+index/64),t,v))[0])
rec=dict(ck='tt',tx_wave=str(files[0]),basis='WORD_CLK40 diagnostic, edge-counting preparation failed',
    tx_ui_ps=ui*1e12,seg_prbs_errors=errors,phase_index=index,rotation=rotation,checked=count,
    margin_mV=-1e3*neg_margin,seam_mV=seam,channel_cm=10.)
assert hashes=={str(p):check_far.digest(p) for p in files}
(source/'inputs.json').write_text(json.dumps(hashes,indent=2))
(source/'prep_tt_10cm.json').write_text(json.dumps(rec,indent=2))
np.savez(source/'emf_tt_10cm.npz',p=waves[0],n=waves[1],inv=False)
(source/'fl6.py').symlink_to(root/'fl6.py')
route_fe.main(source,here.parent.parent/'killers/k4/wired/bootpath/spef/top_max.spef',here/'word-max','FE_tt')
