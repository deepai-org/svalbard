"""Check early RF ring state without promoting a short trace to a startup pass."""
import gzip,io,json,sys,hashlib,tempfile,re
from pathlib import Path
import numpy as np
from nodes import build,here,startup
if not __debug__:raise RuntimeError('assertions required')

def state(t,o,rail):
    assert o.shape==(8,len(t)) and np.min(rail)>1
    x=o/rail
    hi=x>=.8
    lo=x<=.2
    even1=np.all(hi[1::2]&lo[::2],axis=0)
    even2=np.all(hi[::2]&lo[1::2],axis=0)
    anti=np.all((hi[:4]&lo[4:])|(lo[:4]&hi[4:]),axis=0)
    def span(mask):
        edges=np.diff(np.r_[False,mask,False].astype(int))
        lo=np.flatnonzero(edges==1)
        end=np.flatnonzero(edges==-1)-1
        if not len(lo):return None
        i=int(np.argmax(t[end]-t[lo]))
        return [float(t[lo[i]]),float(t[end[i]])]
    return dict(odd_high_ns=span(even1),even_high_ns=span(even2),
                complementary_ns=span(anti),max_pair_error_V=float(np.max(abs(o[:4]-o[4:]))),
                min_V=o.min(axis=1).tolist(),max_V=o.max(axis=1).tolist(),end_V=o[:,-1].tolist())

def analyze(data,meta):
    a=np.loadtxt(io.BytesIO(data))
    t=a[:,0]*1e9-meta['enable_ns']
    assert np.isfinite(a).all() and np.all(np.diff(t)>0)
    assert abs(t[-1]-55)<.0001 and abs(a[0,0])<1e-13
    # All original signals must reproduce the long run before the changed stop time.
    prior=startup/'evidence'/('board-sparse-'+meta['corner'])
    blob=gzip.decompress((prior/'tran.txt.gz').read_bytes())
    assert hashlib.sha256(blob).hexdigest()==json.loads((prior/'metrics.json').read_text())['trace_sha256']
    n=int(t.searchsorted(54))
    ref=np.loadtxt(io.BytesIO(blob),max_rows=n)
    if 'diagnostic' in meta:
        # Width edits change solver time points. Require the original FF deck,
        # exact keeper transform and the same controls instead of equal outputs.
        assert meta['corner']=='ff' and meta['diagnostic']=='keeper widths doubled with v9 parasitics'
        assert meta['hashes']['tb.cir']==json.loads((here/'evidence/nodes-ff/inputs.json').read_text())['hashes']['tb.cir']
    else:assert np.array_equal(a[:n,:-8],ref)
    x=dict(zip(meta['columns'],a[:,1:].T,strict=True))
    early=(t>=-5)&(t<=-1)
    m=t>=20
    assert early.any() and m.any()
    rail=x['vdd']
    assert min(rail[m])>3
    for key in ['pll_cdr.EN','cdr.cdr_en','cdr.pfd_mode','core_bias.EN_pll_ring_rx']:
        assert max(x[key][early]/rail[early])<.1 and min(x[key][m]/rail[m])>.9,key
    hold=x['pll_cdr.HOLD']/rail.clip(.01)
    assert min(hold[early])>.9 and max(hold[m])<.1
    steps=np.diff(t)[m[1:]]*1e3
    assert steps.max()<20
    out=dict(sha256=hashlib.sha256(data).hexdigest(),rows=len(t),max_step_ps=float(steps.max()),
             steps_above_4p1ps=int(sum(steps>4.1)),corner=meta['corner'])
    for key in ['rx','pll_cdr.HOLD','pll_cdr.ATB_VCTRL','pll_cdr.IBIAS','pll_cdr.PH0','pll_cdr.REF']:
        v=x[key][m]
        r=(x['rx'] if key=='pll_cdr.PH0' else rail)[m]/2
        out[key]=dict(min_V=float(v.min()),max_V=float(v.max()),end_V=float(v[-1]),
                      rises=int(np.count_nonzero((v[:-1]<r[:-1])&(v[1:]>=r[1:]))))
    o=np.array([x[f'xpll.xring.o{i}.t0'] for i in range(8)])
    out.update(state(t[m],o[:,m],x['rx'][m]))
    return out

def verify(d,archive=False):
    meta=json.loads((d/'inputs.json').read_text())
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'deck'
        if 'diagnostic' in meta:
            from keeper import build as experiment
            experiment(path)
        else:build(path,meta['corner'])
        for f in path.iterdir():
            if archive or f.name in ('inputs.json','tb.cir'):
                assert f.read_bytes()==(d/f.name).read_bytes(),f
    if archive:
        assert (d/'sim.exit').read_text().strip()=='0'
        log=(d/'tb.cir.log').read_text()
        n,=re.findall(r'No. of Data Rows\s*:\s*(\d+)',log)
        data=(d/'tran.txt').read_bytes()
        assert data.count(b'\n')==int(n)
    else:data=gzip.decompress((d/'tran.txt.gz').read_bytes())
    result=analyze(data,meta)
    if archive:
        dest=here/'evidence'/('keeper-ff' if 'diagnostic' in meta else 'nodes-'+meta['corner'])
        dest.mkdir()
        for name in ('tb.cir','inputs.json'):(dest/name).write_bytes((d/name).read_bytes())
        (dest/'tran.txt.gz').write_bytes(gzip.compress(data,compresslevel=3,mtime=0))
        (dest/'metrics.json').write_text(json.dumps(result,indent=2)+'\n')
    else:assert result==json.loads((d/'metrics.json').read_text())
    return result

def controls():
    t=np.arange(21)
    rail=3*np.ones_like(t)
    z=np.zeros((8,len(t)))
    for side in [0,1]:
        x=z.copy()
        x[side::2]=3
        q=state(t,x,rail)
        assert q['odd_high_ns' if side else 'even_high_ns']==[0,20]
        x[4:]=3-x[4:]
        q=state(t,x,rail)
        assert q['complementary_ns']==[0,20] and not q['odd_high_ns'] and not q['even_high_ns']
    assert not state(t,z,rail)['odd_high_ns']
if __name__=='__main__':
    controls()
    if len(sys.argv)>1:print(json.dumps(verify(Path(sys.argv[-1]),'--archive' in sys.argv),indent=2))
