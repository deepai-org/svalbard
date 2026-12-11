"""Compare two clock traces after the same diagnostic low pulse."""
from pathlib import Path
import gzip,hashlib,json
import numpy as np
root=Path(__file__).resolve().parent
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def load(folder,step):
    path=root/'rc-sensitivity'/folder
    meta=json.loads((path/'result.json').read_text())
    assert sha(path/'tb.cir')==meta['deck']
    assert sha(root/'startup/new-rc/startup.json')==meta['base']
    s=(path/'tb.cir').read_text()
    base=(root/'startup/new-rc/tb.cir').read_text()
    pulse=' 10n 2.95 10.1n 0 15n 0 15.1n 2.95'
    assert s.count(pulse)==1 and s.replace(pulse,'').replace(f'0 {step}p uic','0 4p uic')==base
    wave=path/'tran.txt.gz'
    assert hashlib.sha256(gzip.decompress(wave.read_bytes())).hexdigest()==meta['wave']
    d=np.loadtxt(wave)
    t=d[:,0]
    assert np.isfinite(d).all() and 0<np.diff(t).min() and np.diff(t).max()<step*1.01e-12
    assert abs(t[-1]-45e-9)<1e-13
    events={}
    for k,col,th in [('ph0',9,1.475),('ckp0',11,1.65)]:
        v=d[:,col]
        edges=t[1:][(v[1:]>th)&(v[:-1]<=th)]*1e9
        np.testing.assert_allclose(edges,meta[k]['edges_ns'],atol=1e-8,rtol=0)
        events[k]=edges[edges>20]
        assert len(events[k])==13
    return events
a,b=load('reenable',4),load('reenable-2ps',2)
print(json.dumps({k:dict(rises=len(a[k]),max_delta_ps=1000*max(abs(a[k]-b[k]))) for k in a},indent=2))
