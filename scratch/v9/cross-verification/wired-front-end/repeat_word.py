"""Compare one threshold against both full periods in the same repeated stimulus."""
from pathlib import Path
import hashlib,subprocess,json,io
import numpy as np
p=Path('word-max')
raw=subprocess.check_output(['zstd','-qdc',p/'fe.txt.zst'])
assert hashlib.sha256(raw).hexdigest()==json.loads(Path('word-validated.json').read_text())['raw_sha256']
d=np.loadtxt(io.BytesIO(raw))
with np.load(p/'sl_FE_tt.npz') as f:
    ui=float(f['ui'])
    saved=(f['p']-f['n'])*1e3
t=d[:,0]
assert np.all(np.diff(t)>0) and abs(t[-1]-349.145e-9)<1e-13
periods=[]
for start in [.2,1.2]:
    tg=start*(381*ui)+np.arange(381*64)*ui/64
    assert t[0]<tg.min() and tg.max()<t[-1]
    periods.append((np.interp(tg,t,d[:,5])-np.interp(tg,t,d[:,6]))*1e3)
np.testing.assert_allclose(periods[1],saved,atol=1e-7,rtol=0)
assert abs(max(abs(periods[0]-periods[1]))-json.loads((p/'FE_tt/result.json').read_text())['steady_maxdiff_mV'])<1e-6
best=json.loads(Path('threshold.json').read_text())['word-max']['best_gap']
seq=[True]*7
while len(seq)<381:seq.append(seq[-7]^seq[-6])
bits=np.roll(seq,best['rotation'])
values=np.array(periods).reshape(2,381,64)[:,:,best['phase']]
lo,hi=values[0,~bits].max(),values[0,bits].min()
assert hi>lo
out={}
for key,level in [('zero',0.),('first_period_midpoint',(hi+lo)/2),('second_period_midpoint',best['midpoint_mV'])]:
    out[key]=dict(threshold_mV=level,errors=[np.flatnonzero((v>level)!=bits).tolist() for v in values],
        min_signed_mV=np.min(np.where(bits,values-level,level-values),axis=1).tolist())
print(json.dumps(out,indent=2))
