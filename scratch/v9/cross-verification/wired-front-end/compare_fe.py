"""Find the same sampling phase and bit alignment for both interconnect corners."""
from pathlib import Path
import json,numpy as np
from check_eye import check
reference=None
waves=[]
for corner in ('min','max'):
    folder=Path(corner+'-FE_tt')
    report=json.loads((folder/'FE_tt/result.json').read_text())
    meta=json.loads((folder/'inputs.json').read_text())
    spef,=[s for s in meta['inputs'] if s.endswith('top_'+corner+'.spef')]
    meta['inputs'].pop(spef)
    fixed=[meta['inputs'],meta['image'],{k:report[k] for k in ('case','fe','ui_ps','period_ns','T_ns','corner','temp','vdd','tcode','ctle_code','hs_vbias','hs_term_vcm','prep','sha256')}]
    if reference is None:reference=fixed
    assert reference==fixed and check(folder)==json.loads((folder/'eye.json').read_text())
    with np.load(folder/'sl_FE_tt.npz') as f:waves.append((f['p']-f['n']).reshape(381,64))
a,b=waves
valid=(np.sign(a)==np.sign(b)).all(axis=0)
phases=sorted(set.intersection(*[set(check(Path(c+'-FE_tt'))['exact_phases']) for c in ['min','max']]))
assert valid[phases].all()
start,=[p for p in phases if (p-1)%64 not in phases]
seq=[(start+i)%64 for i in range(len(phases))]
assert sorted(seq)==phases
for v in waves:
    for i,j in zip(seq,seq[1:]):assert np.array_equal(np.sign(v[:,i]),np.roll(np.sign(v[:,j]),-int(j==0)))
margin=np.minimum(abs(a),abs(b)).min(axis=0)*2000
best=max(phases,key=margin.__getitem__)
print(json.dumps(dict(shared_phases=seq,best_phase=best,minimum_mVppd=margin[best]),indent=2))
