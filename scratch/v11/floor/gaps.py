"""Distinguish RF latency from missing PH0 periods after the first edge."""
import hashlib,json,gzip,io,sys
from pathlib import Path
import numpy as np
if not __debug__:raise RuntimeError('assertions required')
here=Path(__file__).resolve().parent
v10=here.parents[1]/'v10/rf-startup'
def summarize(t,x):
    z=x['pll_cdr.PH0']-x['rx']*.5
    j=np.flatnonzero((z[:-1]<=0)&(z[1:]>0)&(t[1:]>=0))
    rise=t[j]-z[j]*np.diff(t)[j]/np.diff(z)[j]
    vc=x['pll_cdr.ATB_VCTRL']
    enabled=t>=0
    m=dict(first_ns=float(rise[0]) if len(rise) else None,rises=len(rise),
           peak_lock_V=float(max(x['pll_cdr.LOCK'][enabled])),
           bias_at_ns=[20,55,100,150,200,220,260,300,320])
    for name in ('pll_cdr.IBIAS','pll_cdr.ATB_VCTRL','rx'):
        m[name]=np.interp(m['bias_at_ns'],t,x[name]).tolist()
    if len(rise)>1:
        m.update(max_interrise_ns=float(max(np.diff(rise))),last_ns=float(rise[-1]),
            after_first_silence_ns=float(max(np.diff(np.r_[rise,t[-1]]))),
            vctrl_min_after_first_V=float(min(vc[t>=rise[0]])),
            above_5ns=int(sum(np.diff(np.r_[rise,t[-1]])>5)),MHz=float(1000/np.mean(np.diff(rise))))
    return m
def baseline(c):
    folder=v10/'evidence'/('board-sparse-'+c)
    m=json.loads((folder/'inputs.json').read_text())
    result=json.loads((folder/'metrics.json').read_text())
    raw=gzip.decompress((folder/'tran.txt.gz').read_bytes())
    assert hashlib.sha256(raw).hexdigest()==result['trace_sha256']
    a=np.loadtxt(io.BytesIO(raw))
    t=a[:,0]*1e9-m['enable_ns']
    assert np.all(np.diff(t)>0) and abs(t[-1]-320)<.0001
    x=dict(zip(m['columns'],a[:,1:].T,strict=True))
    r=summarize(t,x)
    assert r['rises']==len(result['pll_cdr.PH0']['rises_ns'])
    r.update(sha256=result['trace_sha256'],violations=result['steps_above_4p1ps'])
    return r
if __name__=='__main__':
    r={c:baseline(c) for c in ('tt','ss','ff')}
    out=here/'original.json'
    if sys.argv[1:]==['--record']:out.write_text(json.dumps(r,indent=2)+'\n')
    else:assert r==json.loads(out.read_text())
    for c,m in r.items():print(c,*(round(m[k],4) for k in ('first_ns','rises','after_first_silence_ns','MHz','peak_lock_V','vctrl_min_after_first_V','violations')))
