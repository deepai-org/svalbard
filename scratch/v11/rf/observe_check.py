"""Trace propagation and edge counts through RF CLK_OBS. No lock inference."""
import gzip,hashlib,io,json,sys,tempfile
from pathlib import Path
import numpy as np
from observe import build,startup
here=Path(__file__).resolve().parent
if not __debug__:raise RuntimeError('assertions required')
def edges(t,y,level=1.65):
    pos=np.flatnonzero((y[:-1]<level)&(y[1:]>=level))
    return t[pos]+(level-y[pos])*np.diff(t)[pos]/np.diff(y)[pos]
def summarize(t,x):
    r=edges(t,x)
    r=r[r>=5]
    return dict(rises_ns=np.round(r,6).tolist(),min_V=float(min(x[t>=5])),max_V=float(max(x[t>=5])),
                mean_MHz=float(1000*(len(r)-1)/(r[-1]-r[0])) if len(r)>1 else None)
def verify(d,archive):
    info=json.loads((d/'inputs.json').read_text())
    src=info['src']
    playback=info['drive']!='ideal640'
    trace=(startup/'evidence/board-sparse-tt' if src==14 else here/'evidence/txplay16') if playback else None
    with tempfile.TemporaryDirectory() as td:
        fresh=Path(td)/'test'
        if 'divider_log2' in info:
            from obs_sweep import build as sweep
            sweep(fresh,src,info['divider_log2'],trace)
        else:build(fresh,src,trace)
        for p in fresh.iterdir():
            if archive or p.name in ('tb.cir','inputs.json'):
                assert p.read_bytes()==(d/p.name).read_bytes(),p
    if archive:
        assert (d/'sim.exit').read_text().strip()=='0'
        log=(d/'tb.cir.log').read_text()
        assert 'ngspice-46 done' in log and 'aborted' not in log and 'Error:' not in log
        data=(d/'tran.txt').read_bytes()
    else:data=gzip.decompress((d/'tran.txt.gz').read_bytes())
    a=np.loadtxt(io.BytesIO(data))
    t=a[:,0]*1e9
    assert np.isfinite(a).all() and abs(t[0])<1e-7 and abs(t[-1]-info['stop'])<.011
    assert np.all(np.diff(t)>0) and max(np.diff(t))<.01001
    nodes=dict(zip(info['columns'],a[:,1:].T,strict=True))
    stages={n:summarize(t,v) for n,v in nodes.items()}
    pre=edges(t,a[:,3]);pad=edges(t,a[:,-1]);ck=edges(t,a[:,2])
    pre=pre[pre>=5];pad=pad[pad>=5]
    if not playback and 'divider_log2' in info:
        assert len(edges(t,a[:,1]))==80 and max(abs(a[t>136,1]))<.001
    counts=np.diff(ck.searchsorted(pre))
    result=dict(src=src,trace_sha256=hashlib.sha256(data).hexdigest(),stages=stages,
                cycles_per_pre_rise=counts.tolist(),counts=[len(ck[ck>=5]),len(pre),len(pad)],
                complete_div4_intervals=bool(len(counts) and np.all(counts==4)))
    if archive:
        dest=here/'evidence'/d.name
        dest.mkdir(exist_ok=True)
        for name in ('inputs.json','tb.cir'):(dest/name).write_bytes((d/name).read_bytes())
        (dest/'tran.txt.gz').write_bytes(gzip.compress(data,compresslevel=3,mtime=0))
        (dest/'metrics.json').write_text(json.dumps(result,indent=2)+'\n')
    else:assert result==json.loads((d/'metrics.json').read_text())
    print(d.name,result['counts'],result['cycles_per_pre_rise'],stages['pad'])
if __name__=='__main__':
    x=np.arange(0,10,.01)
    assert len(edges(x,x*0))==0 and len(edges(x,1.65+np.sin(x*np.pi)))==4
    verify(Path(sys.argv[-1]),'--archive' in sys.argv)
