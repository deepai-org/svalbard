"""Replay matched v8/v9 ring startup measurements without the simulation workspace."""
import gzip,hashlib,io,json
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parent
def sha(x):return hashlib.sha256(x).hexdigest()
summary={}
fixed=[]
for model in ('old','new'):
    p=root/'sparse'/(model+'-gear')
    meta=json.loads((p/'result.json').read_text())
    hashes=meta['inputs'].copy()
    assert hashes.pop('pt_pll_ring.rc.spice')==sha((root/model/'rcx/pt_pll_ring.rc.spice').read_bytes())
    assert hashes['retry_sparse.py']==sha((root/'retry_sparse.py').read_bytes())
    assert hashes['tb.cir']==sha((p/'tb.cir').read_bytes())
    assert (p/'tb.cir').read_text()==(root/'refine/new-rc/tb.cir').read_text().replace('.options klu','.options sparse')
    fixed.append([hashes,meta['image']])
    data=gzip.decompress((p/'tran.txt.gz').read_bytes())
    assert sha(data)==meta['wave']
    d=np.loadtxt(io.BytesIO(data))
    t=d[:,0]
    assert d.shape[1]==12 and np.isfinite(d).all() and abs(t[-1]-45e-9)<1e-13
    assert np.all((np.diff(t)>0)&(np.diff(t)<2.01e-12))
    result=summary[model]={}
    for k,j,h in [('ph0',9,1.475),('ckp0',11,1.65)]:
        y=d[:,j]
        rises=np.flatnonzero(np.diff((y>h).astype(int))==1)+1
        np.testing.assert_allclose(t[rises]*1e9,meta[k]['edges_ns'],rtol=0,atol=1e-8)
        late=t[rises][t[rises]>20e-9]
        result[k]=dict(count=len(late),swing_mV=float(np.ptp(y[t>20e-9])*1000),last_ns=float(late[-1]*1e9) if len(late) else None)
assert fixed[0]==fixed[1]
assert summary==json.loads((root/'sparse/comparison.json').read_text())
print(json.dumps(summary,indent=2))
