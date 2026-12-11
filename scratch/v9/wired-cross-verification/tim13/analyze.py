import hashlib
import json
from pathlib import Path
import numpy as np
p=Path(__file__).parent
wave=np.loadtxt(p/'wave_q_pll_ring_core.v9.txt')
assert wave.shape[1]==9 and wave[-1,0]>44.99e-9
t=wave[:,0]
edges=[]
for y in wave[:,1:].T:
    i=np.flatnonzero((y[:-1]<1.475)&(y[1:]>=1.475))
    edges.append(t[i]+(1.475-y[i])*(t[i+1]-t[i])/(y[i+1]-y[i]))
cycles=[]
for a,b in zip(edges[0],edges[0][1:]):
    if a<10e-9:continue
    phases=[[a]]+[e[(e>=a)&(e<b)] for e in edges[1:]]
    assert all(len(v)==1 for v in phases)
    ordered=sorted((v[0],n) for n,v in enumerate(phases))
    widths=np.diff([x for x,n in ordered]+[b])
    cycles.append((b-a,[n for x,n in ordered],widths))
assert len(cycles)>=8 and len({tuple(c[1]) for c in cycles})==1
period=float(np.median([c[0] for c in cycles]))
spacings=np.median([c[2] for c in cycles],axis=0)
report=dict(cycles=len(cycles),frequency_MHz=1e-6/period,phase_order=cycles[0][1],median_spacings_ps=(spacings*1e12).tolist(),worst_spacing_deviation_ps=float(max(abs(spacings-period/8))*1e12),image=(p/'image').read_text().strip(),sha256={f:hashlib.file_digest((p/f).open('rb'),'sha256').hexdigest() for f in ['test.sp','q_pll_ring_core.v9.rc.spice','wave_q_pll_ring_core.v9.txt']})
(p/'independent.json').write_text(json.dumps(report,indent=2)+'\n')
