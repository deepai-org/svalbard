"""Verify the regulator stimulus and report both outputs around each enable."""
from pathlib import Path
import io, gzip, hashlib, json, subprocess, sys, tempfile
import numpy as np
here=Path(__file__).resolve().parent

def check(corner,src=None,board=False):
    dst=here/'evidence'/(('board-rail-' if board else 'r3-')+corner)
    with tempfile.TemporaryDirectory() as tmp:
        ref=Path(tmp)/'model'
        args=[str(here/'board.py'),str(ref),corner,'rail'] if board else [str(here/'rail.py'),str(ref),corner]
        subprocess.run([sys.executable,'-B',*args],check=True)
        if src:
            assert (src/'sim.exit').read_text().strip()=='0'
            assert 'No. of Data Rows' in (src/'tb.cir.log').read_text()
            for p in ref.iterdir():
                assert p.read_bytes()==(src/p.name).read_bytes(),p
            data=(src/'tran.txt').read_bytes()
        else:
            data=gzip.decompress((dst/'tran.txt.gz').read_bytes())
            for name in ('inputs.json','tb.cir'):
                assert (ref/name).read_bytes()==(dst/name).read_bytes()
        info=json.loads((ref/'inputs.json').read_text())
    e=info['events_ns']
    a=np.loadtxt(io.BytesIO(data))
    assert a.shape[1]==8 and np.isfinite(a).all()
    t,vin,tx,rx,byp,txen,rxen,i=a.T
    t=t*1e9
    assert t[0]<1 and abs(t[-1]-e['restart']-25000)<.01 and min(np.diff(t))>0
    assert vin[0]<.01 and vin[-1]>3.2 and max(byp)>3 and byp[-1]<.01
    if board:
        assert e['restart']-e['off']==100500
        assert np.max(np.diff(vin)/np.diff(t))*1000<=.30001
    for v,expected in [(txen,[e['tx']+500]),(rxen,[e[k]+50 for k in ('start','off','restart')]),(byp,[e['bypass']+5])]:
        threshold=vin[-1]/2 if v is byp else .5
        idx=np.where(np.diff((v>threshold).astype(int))!=0)[0]
        crosses=t[idx]+(threshold-v[idx])*np.diff(t)[idx]/np.diff(v)[idx]
        assert np.allclose(crosses[crosses>14000],expected,rtol=0,atol=.1)
    report=dict(sha256=hashlib.sha256(data).hexdigest(),rows=len(t),corner=corner)
    for key in ('tx','start','off','restart'):
        when=e[key]
        mask=(t>=when)&(t<when+5000)
        report[key]={}
        for rail,v in [('tx',tx),('rx',rx)]:
            report[key][rail]=dict(before_V=np.interp(when-1,t,v),min_5us_V=min(v[mask]),
                                    max_5us_V=max(v[mask]),after_5us_V=np.interp(when+5000,t,v))
    if src:
        dst.mkdir(exist_ok=True)
        for name in ('tb.cir','inputs.json'):
            (dst/name).write_bytes((src/name).read_bytes())
        (dst/'tran.txt.gz').write_bytes(gzip.compress(data,mtime=0))
        (dst/'metrics.json').write_text(json.dumps(report,indent=2)+'\n')
    else:
        assert json.loads((dst/'metrics.json').read_text())==report
    print(corner,report['restart']['rx'])

if __name__=='__main__':
    if len(sys.argv)==2 and sys.argv[1]!='--board':
        src=Path(sys.argv[1])
        check(src.name.split('-')[-1],src,src.name.startswith('board-rail-'))
    else:
        for c in ['tt','ss','ff']:check(c,board='--board' in sys.argv)
