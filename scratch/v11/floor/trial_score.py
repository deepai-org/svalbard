"""Score transient screening runs. No silicon or release pass is inferred."""
from pathlib import Path
import gzip, hashlib, json, sys, tempfile
import numpy as np
from ring_trial import here, sha
from final_ring import build
from gaps import summarize
from clock_check import analyze, clocks
if not __debug__:raise RuntimeError('requires assertions')

def pauses(edges,end):
    intervals=np.diff(edges)
    # Classify only complete periods with both neighbours. Endpoint
    # silence and runs of slow cycles retain independent measurements.
    isolated=np.flatnonzero(intervals[1:-1]>2*np.maximum(intervals[:-2],intervals[2:]))+1
    return dict(over5ns=int(sum(intervals>5)),
                abrupt_after_ns=edges[isolated].tolist(),
                abrupt_periods_ns=intervals[isolated].tolist(),
                tail_ns=float(end-edges[-1]) if len(edges) else None)

def score(a,m):
    assert np.isfinite(a).all()
    t=a[:,0]*1e9-m['enable_ns']
    assert t[0]<-100 and abs(t[-1]-m['stop_ns'])<.0001 and np.all(np.diff(t)>0)
    x=dict(zip(m['columns'],a[:,1:].T,strict=True))
    # Include an interpolated end point when there is no breakpoint at 320 ns.
    def cut(v):return np.r_[v[t<320],np.interp(320,t,v)]
    report=analyze(cut(t),{k:cut(v) for k,v in x.items()})
    r=dict(initial=report,full=summarize(t,x),rows=len(t))
    dt=np.diff(t)[t[1:]>=20]*1000
    r.update(max_step_ps=float(max(dt)),steps_above_4p1ps=int(sum(dt>4.1)))
    active=t>=20
    for name in ('registered_hold','reset','bias_cap','floor_supply_A','floor_mid','floor_reset','floor_gate',*[f'o{i}' for i in range(8)]):
        if name in x:
            v=x[name]
            r[name]=dict(before=float(np.interp(-1,t,v)),minimum=float(min(v[active])),
                         maximum=float(max(v[active])),end=float(v[-1]))
    for name,target in clocks.items():
        rail='rx' if name in ('pll_cdr.PH0','prescale_hf.CK_IN','pll_cdr.FBCK') else 'vdd'
        z=x[name]-.5*x[rail]
        j=np.flatnonzero((z[:-1]<=0)&(z[1:]>0))
        edges=t[j]-z[j]*np.diff(t)[j]/np.diff(z)[j]
        edges=edges[edges>=0]
        late=edges[edges>=m['stop_ns']-100]
        intervals=np.diff(np.r_[edges,t[-1]])
        r[name]=dict(target_MHz=target,rises_ns=edges.tolist(),
                     MHz_last100=float(1000/np.mean(np.diff(late))) if len(late)>1 else None,
                     max_gap_including_tail_ns=float(max(intervals)) if len(edges) else None,
                     observed_after_first_ns=float(t[-1]-edges[0]) if len(edges) else 0.)
        if target==640:r[name].update(pauses(edges,t[-1]))
    for name in ('clockmux.HF','pll_cdr.FBCK'):
        edges=np.array(r[name]['rises_ns'])
        r[name]['ph0_counts_last100']=np.diff(np.searchsorted(r['pll_cdr.PH0']['rises_ns'],edges[edges>=m['stop_ns']-100])).tolist()
    return r

def check(d,archive=False):
    m=json.loads((d/'inputs.json').read_text())
    with tempfile.TemporaryDirectory() as td:
        fresh=Path(td)/'sim'
        build(fresh,m['corner'],m['variant'],m['stop_ns'])
        for p in fresh.iterdir():
            if archive or p.name in ('inputs.json','tb.cir'):assert sha(p)==sha(d/p.name),p
        if archive:
            log=(d/'tb.cir.log').read_text()
            assert (d/'sim.exit').read_text().strip()=='0' and 'ngspice-46 done' in log
            assert all(k not in log.lower() for k in ('aborted','error:', 'no such vector','timestep too small'))
        digest=hashlib.sha256()
        def rows():
            files=[d/'tran.txt'] if archive else sorted(d.glob('trace-*.gz'))
            for f in files:
                with (open if archive else gzip.open)(f,'rb') as h:
                    for row in h:
                        digest.update(row)
                        yield row
        r=score(np.loadtxt(rows()),m)
        r['trace_sha256']=digest.hexdigest()
        if archive:
            target=here/('rf-{variant}-{corner}-{stop_ns}'.format(**m))
            target.mkdir()
            for name in ('inputs.json','tb.cir'):(target/name).write_bytes((d/name).read_bytes())
            with (d/'tran.txt').open('rb') as h:
                i=0
                while lines:=h.readlines(32*1024**2):
                    (target/f'trace-{i:03d}.gz').write_bytes(gzip.compress(b''.join(lines),compresslevel=2,mtime=0))
                    i+=1
            (target/'result.json').write_text(json.dumps(r,indent=2,allow_nan=False)+'\n')
        else:assert r==json.loads((d/'result.json').read_text())
        print(d.name,r['steps_above_4p1ps'],r['initial']['screen_failures'])
        for k in clocks:print(k,{n:v for n,v in r[k].items() if n!='rises_ns'})
if __name__=='__main__':check(Path(sys.argv[-1]),sys.argv[1]=='--archive')
