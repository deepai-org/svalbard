"""Recalculate PH0 crossing times and the C-only open-loop trim."""
from pathlib import Path
import hashlib,json,sys
import numpy as np
out=Path(__file__).resolve().parent/'open'
trim=json.loads((out/'trim.json').read_text())
meta=json.loads((out/'result.json').read_text())
assert meta['neg']=='open' and meta['tvote']==450e-9 and not meta['pass']
if '--capture' in sys.argv:
    paths={Path(p).name:Path(p) for p in trim['hashes']}
    for p,h in trim['hashes'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h
    data=np.loadtxt(paths['tran.txt'])
    assert data.shape[1]==12 and np.isfinite(data).all() and (np.diff(data[:,0])>0).all()
    assert abs(data[-1,0]-525e-9)<1e-13 and 'VREG vreg 0 2.95' in paths['tb.cir'].read_text()
    np.savez_compressed(out/'ph0.npz',t=data[:,0],y=data[:,9])
with np.load(out/'ph0.npz') as wave:t,y=wave['t'],wave['y']
i=np.flatnonzero((y[:-1]<1.475)&(y[1:]>=1.475))
rises=t[i]+(1.475-y[i])*(t[i+1]-t[i])/(y[i+1]-y[i])
edges=rises[(rises>=350e-9)&(rises<450e-9)]
f=(len(edges)-1)/(edges[-1]-edges[0])
ppm=(4*f/meta['line_rate_bps']-1)*1e6
assert abs(ppm-trim['measured_ppm'])<1e-4
assert trim['trim']==round(trim['vstart']-.001*ppm/trim['slope_ppm_per_mV'],4)
print(json.dumps(dict(edges=len(edges),Hz=f,ppm=ppm,trim_V=trim['trim']),indent=2))
