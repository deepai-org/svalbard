"""Fail-closed diagnostic for the RF line PLL. Not a lock qualification."""
import gzip, hashlib, io, json, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
here=Path(__file__).resolve().parent
ctrl=['cdr.cdr_en','cdr.pfd_mode','core_bias.EN_cdr','core_bias.EN_pll_ring_rx','pll_cdr.EN']
clocks={'clockmux.H2D':40,'cdr.REF_IN':40,'pll_cdr.REF':40,'pll_cdr.PH0':640,
        'prescale_hf.CK_IN':640,'pll_cdr.FBCK':40,'clockmux.HF':40}

def analyze(t,x):
    assert np.isfinite(t).all() and all(np.isfinite(v).all() for v in x.values())
    assert np.all(np.diff(t)>0) and t[0]<-5 and t[-1]>=319.999
    m=(t>=20)&(t<=320.0001)
    # Include the interval crossing 20 ns so missing early data cannot pass.
    assert np.any((t>=-5)&(t<=-1))
    steps=np.diff(t)[t[1:]>=20]*1e3
    bad=[]
    violations=int(np.count_nonzero(steps>4.1))
    if violations:bad.append('sampling grid')
    result={'rows':len(t),'max_step_ps':float(max(steps)),'steps_above_4p1ps':violations}
    for name in ctrl:
        v=x[name]/x['vdd'].clip(.01)
        if max(v[(t>=-5)&(t<=-1)])>.1 or min(v[m])<.9:
            bad.append(name)
    # The CDR drives HOLD high when disabled, then releases the ring
    # PFD for line-PLL operation (analog/wired_rx/README.md).
    hold=x['pll_cdr.HOLD']/x['vdd'].clip(.01)
    if min(hold[(t>=-5)&(t<=-1)])<.9 or max(hold[m])>.1:
        bad.append('pll_cdr.HOLD')
    for name in ['dist','txen','hfen']:
        if min(x[name][m]/x['vdd'][m].clip(.01))<.9:bad.append(name)
    for name in ['rx','tx','vdd','cdr.IBIAS','pll_cdr.IBIAS','pll_cdr.ATB_VCTRL','pll_cdr.HOLD','pll_cdr.LOCK']:
        v=x[name][m]
        result[name]=dict(min_V=float(min(v)),max_V=float(max(v)),end_V=float(v[-1]))
    for name,goal in clocks.items():
        rail=x['rx'] if name in ('pll_cdr.PH0','prescale_hf.CK_IN','pll_cdr.FBCK') else x['vdd']
        v=x[name]-.5*rail
        idx=np.flatnonzero((v[:-1]<=0)&(v[1:]>0)&(t[1:]>=0))
        times=t[idx]-v[idx]*np.diff(t)[idx]/np.diff(v)[idx]
        late=times[times>=220]
        freq=1000/np.mean(np.diff(late)) if len(late)>1 else None
        limit=1000/goal
        # A screening tolerance, not a protocol or jitter limit.
        window=times[times>=20]
        maxgap=max(np.diff(np.r_[20,window,320]))
        if freq is None or abs(freq/goal-1)>.01 or maxgap>1.5*limit:
            bad.append(name)
        result[name]=dict(rises_ns=times.round(6).tolist(),max_gap_ns=float(maxgap),
                           rises_20_320=len(window),MHz_220_320=freq)
    for name in ('clockmux.HF','pll_cdr.FBCK'):
        edges=np.array(result[name]['rises_ns'])
        ph=np.array(result['pll_cdr.PH0']['rises_ns'])
        counts=np.diff(np.searchsorted(ph,edges[edges>=220]))
        result[name]['ph0_cycles']=counts.tolist()
        if len(counts)<2 or np.any(counts!=16):bad.append(name+' division')
    result['screen_failures']=bad
    return result

def selftest():
    t=np.arange(-6,320.003,.004)
    x={k:np.full_like(t,3.) for k in ['rx','tx','vdd','dist','txen','hfen','cdr.IBIAS','pll_cdr.IBIAS','pll_cdr.ATB_VCTRL','pll_cdr.HOLD','pll_cdr.LOCK']}
    x.update({k:3.*(t>=0) for k in ctrl})
    x['pll_cdr.HOLD']=3.*(t<0)
    x.update({k:3.*(((t-.35)%(1000/f))<500/f) for k,f in clocks.items()})
    # Shift divided edges away from the input crossings.
    for k in ('pll_cdr.FBCK','clockmux.HF'):x[k]=np.roll(x[k],40)
    assert analyze(t,x)['screen_failures']==[]
    for k in ctrl+['pll_cdr.HOLD']+list(clocks):
        for level in (0.,3.):
            assert k in analyze(t,dict(x,**{k:np.full_like(t,level)}))['screen_failures']
    assert 'pll_cdr.PH0' in analyze(t,dict(x,**{'pll_cdr.PH0':x['pll_cdr.PH0']*(t<270)}))['screen_failures']
    assert 'clockmux.HF division' in analyze(t,dict(x,**{'clockmux.HF':x['pll_cdr.PH0']}))['screen_failures']
    keep=(t<19.9)|(t>20.1)
    missing=analyze(t[keep],{k:v[keep] for k,v in x.items()})
    assert 'sampling grid' in missing['screen_failures'] and missing['steps_above_4p1ps']==1
    print('synthetic reference passed, stuck HOLD/enables, stopped clocks, short burst, missing samples and wrong division rejected')

def evaluate(folder,archive=False):
    info=json.loads((folder/'inputs.json').read_text())
    script='playback.py' if info.get('feedback') is False else 'cold.py'
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'regen'
        args=[str(here/script),str(path),info['corner']]
        if 'board_case' in info:args=[str(here/'board.py'),str(path),info['corner'],info['board_case']]
        if info.get('board_case')=='sparse':args=[str(here/'sparse.py'),str(path),info['corner']]
        subprocess.run([sys.executable,'-B',*args],check=True)
        for f in path.iterdir():
            if archive or f.name in ('inputs.json','tb.cir'):
                assert f.read_bytes()==(folder/f.name).read_bytes(),f
    if archive:
        assert (folder/'sim.exit').read_text().strip()=='0'
        assert 'No. of Data Rows' in (folder/'tb.cir.log').read_text()
        data=(folder/'tran.txt').read_bytes()
    else:data=gzip.decompress((folder/'tran.txt.gz').read_bytes())
    a=np.loadtxt(io.BytesIO(data))
    t=a[:,0]*1e9-info['enable_ns']
    assert abs(t[-1]-320)<1e-4 and abs(a[0,0])<1e-13
    result=analyze(t,dict(zip(info['columns'],a[:,1:].T,strict=True)))
    result['trace_sha256']=hashlib.sha256(data).hexdigest()
    if archive:
        dst=here/'evidence'/folder.name
        dst.mkdir(exist_ok=True)
        for name in ('inputs.json','tb.cir'):(dst/name).write_bytes((folder/name).read_bytes())
        (dst/'tran.txt.gz').write_bytes(gzip.compress(data,compresslevel=4,mtime=0))
        (dst/'metrics.json').write_text(json.dumps(result,indent=2)+'\n')
    else:assert result==json.loads((folder/'metrics.json').read_text())
    print(folder.name,result['screen_failures'],result['pll_cdr.PH0']['rises_20_320'])
    return result

if __name__=='__main__':
    selftest()
    if len(sys.argv)>1:
        result=evaluate(Path(sys.argv[-1]),'--archive' in sys.argv)
        if result['screen_failures']:sys.exit(1)
