"""Require two complete matched SPARSE traces and recompute late clock events."""
from pathlib import Path
import hashlib,json,numpy as np
root=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
summary={}
for m in ['old','new']:
    folder=root/f'sparse/{m}-gear'
    meta=json.loads((folder/'result.json').read_text())
    assert meta['image']==json.loads((root/'startup/new-rc/startup.json').read_text())['image']
    assert meta['case']==m+'-gear'
    for name,h in meta['inputs'].items():
        assert sha((root if name.endswith('.py') else folder)/name)==h
    for p in folder.glob('*.spice'):
        assert sha(root/'startup'/f'{m}-rc'/p.name)==sha(p)
    assert (folder/'tb.cir').read_text()==(root/'refine/new-rc/tb.cir').read_text().replace('.options klu','.options sparse')
    assert 'Using SPARSE 1.3' in (folder/'tb.cir.log').read_text()
    assert sha(folder/'tran.txt')==meta['wave']
    data=np.loadtxt(folder/'tran.txt')
    t=data[:,0]
    assert data.shape[1]==12 and np.isfinite(data).all() and np.all(np.diff(t)>0)
    assert np.diff(t).max()<2.01e-12 and abs(t[-1]-45e-9)<1e-13
    rows={}
    for key,col,th in [('ph0',9,1.475),('ckp0',11,1.65)]:
        y=data[:,col]
        rises=t[1:][(y[:-1]<=th)&(y[1:]>th)]
        np.testing.assert_allclose(rises*1e9,meta[key]['edges_ns'],rtol=0,atol=1e-8)
        late=rises[(rises>20e-9)&(rises<45e-9)]
        rows[key]=dict(count=len(late),swing_mV=np.ptp(y[t>20e-9])*1e3,last_ns=float(late[-1]*1e9) if len(late) else None)
    summary[m]=rows
print(json.dumps(summary,indent=2))
