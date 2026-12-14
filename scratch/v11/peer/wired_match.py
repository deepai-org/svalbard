"""Compare the C-only v6 and v9 rings with the same n5 slicer and v9 line waveform."""
from pathlib import Path
import hashlib,json,sys,shutil,tempfile,re
import numpy as np

if not __debug__:raise RuntimeError('assertions required')
here=Path(__file__).resolve().parent
scratch=here.parents[1]
project=scratch.parent/'projects/programmable_transceiver_platform'
front=scratch/'v9/cross-verification/wired-front-end'
sys.path.insert(0,str(front))
import score_loop as legacy
original=scratch/'v6/firstlight-wired/runs/FL_tt_slrc/result.json'
base=front/'loop-results/FL_tt_slrc_n5'
def read(p):return json.loads(p.read_bytes())
def write(p,x):p.write_text(json.dumps(x,indent=2)+'\n')
def build(d,case='v6'):
    assert case in ('v6','v9-long','v9-swap','v9-swap-short')
    v6=read(original)
    v9=read(base/'result.json')
    for k in ['rail_v','vreg_v','corner','samplers','line_rate_bps','T','tvote','thold','settle','fl']:
        assert v6[k]==v9[k],k
    assert v6['samplers']=='rc' and v6['line_rate_bps']==2400720000
    raw=legacy.test_deck('FL_tt_slrc',True)
    meta=read(base/'completion.json')
    assert hashlib.sha256(raw).hexdigest()==next(v for k,v in meta['hashes'].items() if k.endswith('/tb.cir'))
    old=b'1.1388'
    assert raw.count(old)==3 and raw.count(b'pll_ring_v9.spice')==1
    assert b'VPRE pre 0 1.1388' in raw and b'.ic v(vctrl)=1.1388 v(xpll.a_4186_42096#)=1.1388' in raw
    vc=('%.4f'%v6['vstart_cal']).encode()
    assert vc==b'1.1427'
    text=raw.replace(old,vc).replace(b'pll_ring_v9.spice',b'pll_ring.ext.spice')
    if case!='v6':
        text=raw
        if case!='v9-swap-short':
            assert text.count(b'tran 5p 1.549e-06 0 4p uic')==1
            text=text.replace(b'tran 5p 1.549e-06',b'tran 5p 4.870e-06')
        assert len([r for r in text.splitlines() if r.startswith((b'VINP ',b'VINN ')) and r.endswith(b') r=0')])==2
        if 'swap' in case:
            assert text.count(b'VINP inp 0 PWL(')==text.count(b'VINN inn 0 PWL(')==1
            text=text.replace(b'VINP inp 0 PWL(',b'VINP inn 0 PWL(').replace(b'VINN inn 0 PWL(',b'VINN inp 0 PWL(')
    d.mkdir()
    (d/'tb.cir').write_bytes(text)
    models=[project/'analog/timing/generated/pll_ring.ext.spice',scratch/'v6/wrx01/xk/cdr.rcfix.spice']
    models.extend(project/'analog/wired_rx/generated'/p for p in ('slicer.rc.spice','ptrim.ext.spice'))
    if case!='v6':models[0]=here/'pll_ring_v9.spice'
    for p in models:
        assert 'sha256:'+legacy.digest(p)==(v6 if case=='v6' else v9)['sha256'][p.name]
        if p!=models[0]:assert v9['sha256'][p.name]==v6['sha256'][p.name]
        assert b'.include '+p.name.encode()+b'\n' in text
        shutil.copyfile(p,d/p.name)
    write(d/'inputs.json',dict(image=read(base/'inputs.json')['image'],sha256={p.name:legacy.digest(p) for p in sorted(d.iterdir())},
        v6_record=legacy.digest(original),v9_record=legacy.digest(base/'result.json'),calibration_V=float(vc if case=='v6' else old)))

def capture(d,dest,case):
    assert (d/'sim.exit').read_text().strip()=='0'
    log=(d/'tb.cir.log').read_text()
    assert 'Simulation executed from .control section' in log and 'aborted' not in log and 'Error:' not in log
    with tempfile.TemporaryDirectory() as tmp:
        fresh=Path(tmp)/'fresh'
        build(fresh,case)
        for p in fresh.iterdir():assert p.read_bytes()==(d/p.name).read_bytes()
    a=np.loadtxt(d/'tran.txt')
    t=a[:,0]
    rows,=re.findall(r"No[.] of Data Rows : ([0-9]+)",log)
    assert len(t)==int(rows)
    stop=4.870e-6 if case in ('v9-long','v9-swap') else 1.549e-6
    assert np.isfinite(a).all() and a.shape[1]==12 and t[0]<5e-12 and abs(t[-1]-stop)<1e-12
    dt=np.diff(t)
    assert min(dt)>=0 and max(dt)<=4.1e-12
    duplicate=np.flatnonzero(dt==0)
    # Decimal output can round adjacent solver times to the same text.
    # Require the same side of each threshold and no sample in the tied interval.
    for col,level in [(1,1.65),(9,1.475),(11,1.65)]:
        assert np.array_equal(a[duplicate,col]>level,a[duplicate+1,col]>level)
        assert not np.any(a[duplicate,col]==level) and not np.any(a[duplicate+1,col]==level)
    audit=dict(tied_rows=len(duplicate),max_step_ps=float(dt.max()*1e12),
        ties_at_s=t[duplicate].tolist(),max_tied_delta_V=float(np.max(abs(a[duplicate,1:]-a[duplicate+1,1:]),initial=0)))
    def rises(col,v):
        y=a[:,col]-v
        i=np.flatnonzero((y[:-1]<0)&(y[1:]>=0))
        return t[i]-y[i]*np.diff(t)[i]/np.diff(y)[i]
    q=rises(1,1.65)
    u=q[1:-1,None]+np.median(np.diff(q))*np.array([-.05,-.05,.45,.45])
    idx=t.searchsorted(u)
    assert idx.min()>0 and idx.max()<len(t)
    assert not np.isin(idx,np.concatenate([duplicate,duplicate+1,duplicate+2])).any()
    dest.mkdir()
    np.savez_compressed(dest/'events.npz',q=q,ph=rises(9,1.475),ck=rises(11,1.65),end=t[-1],rows=len(t),
        direct=a[idx,np.arange(2,6)],linear=np.stack([np.interp(u[:,i],t,a[:,2+i]) for i in range(4)],axis=1),hold_min=a[t>75e-9,10].min())
    write(dest/'source.json',dict(time_audit=audit,inputs=read(d/'inputs.json'),trace=legacy.digest(d/'tran.txt'),events=legacy.digest(dest/'events.npz')))

def measure(p,limit=2092):
    with np.load(p/'events.npz') as data:
        q,ph,ck=(data[k] for k in ('q','ph','ck'))
        assert all(np.all(np.diff(v)>0) for v in (q,ph,ck))
        assert limit in (2092,10000)
        stop=4.870e-6 if limit==10000 else 1.549e-6
        assert abs(data['end']-stop)<1e-12
        window=np.repeat(q[:-2]>675e-9,4)
        phase=ck[ck>675e-9]*2400720000%1
        span=float(np.ptp((phase-np.angle(np.mean(np.exp(2j*np.pi*phase)))/(2*np.pi)+.5)%1))
        end=stop if limit==10000 else read(base/'result.json')['T']
        edges=ph[(ph>=end-400e-9)&(ph<end)]
        ppm=float(((len(edges)-1)/np.ptp(edges)*4/2400720000-1)*1e6)
        hold=float(data['hold_min'])
        result=dict(available=int(window.sum()),phase_span_ui=span,end_ppm=ppm,hold_min_V=hold)
        for method in ('direct','linear'):
            x=(data[method]>1.65).ravel()
            indices=np.flatnonzero(window)[:limit]
            assert indices[0]>=7
            errors=int(np.count_nonzero(x[indices]^x[indices-7]^x[indices-6]))
            count,rotation=legacy.sequence_errors(x[indices])
            result[method]=dict(checked=len(indices),recurrence=errors,mismatches=count,rotation=rotation,
                passes_numeric_limits=bool(len(indices)==limit and not errors and not count and abs(ppm)<300 and span<.35 and hold>2.9))
        return result

def check():
    legacy.controls()
    for case in ('FL_tt_slrc_n5','NEG_swap_tt'):
        p=base.parent/case
        r=legacy.score(p,n5=p==base)
        assert r==read(p/'score.json')
        m=measure(p)
        assert abs(m['phase_span_ui']-r['phase_span_ui'])<1e-8 and abs(m['end_ppm']-r['end_ppm'])<1e-5
        if p==base:
            assert m['available']==2092 and m['direct']['mismatches']==r['bit_mismatches']==304
            assert m['direct']['recurrence']==r['recurrence_errors']==300
        else:assert m['direct']['mismatches']>0 and m['direct']['recurrence']>0
        print(case,m)
if __name__=='__main__':
    check()
    case=sys.argv[-1].split('=')[1] if sys.argv[-1].startswith('--case=') else 'v6'
    assert case in ('v6','v9-long','v9-swap','v9-swap-short')
    limit=10000 if case in ('v9-long','v9-swap') else 2092
    dest=here/('matched-'+case)
    if sys.argv[1:2]==['--build']:build(Path(sys.argv[2]),case)
    else:
        if sys.argv[1:2]==['--archive']:
            capture(Path(sys.argv[2]),dest,case)
            write(dest/'metrics.json',measure(dest,limit))
        with tempfile.TemporaryDirectory() as tmp:
            fresh=Path(tmp)/'fresh'
            build(fresh,case)
            src=read(dest/'source.json')
            assert src['inputs']==read(fresh/'inputs.json') and src['events']==legacy.digest(dest/'events.npz')
        if case=='v9-long':
            with np.load(dest/'events.npz') as actual,np.load(base/'events.npz') as old:
                assert np.array_equal(actual['q'][:len(old['q'])],old['q'])
                for method in ('linear','direct'):
                    def prefix(z):return z[method][z['q'][:-2]>675e-9].ravel()[:2092]>1.65
                    assert np.array_equal(prefix(actual),prefix(old))
        result=measure(dest,limit)
        assert result==read(dest/'metrics.json')
        print(case,result)
