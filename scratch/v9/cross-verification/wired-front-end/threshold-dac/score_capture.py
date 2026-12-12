"""Check the loaded threshold experiment at the slicer and capture pins."""
import gzip
import io
import json
from pathlib import Path
import sys

import numpy as np
from check_capture import verify
import replay

def logic(samples):
    return ''.join('0' if v<.7 else '1' if v>2.6 else '?' for v in samples)

def measure(raw,meta):
    a=np.loadtxt(io.BytesIO(raw))
    t=a[:,0]*1e9
    assert np.isfinite(a).all() and t[0]<.01 and np.all(np.diff(t)>0)
    assert np.diff(t).max()<.016 and abs(t[-1]-30-20*len(meta['levels']))<1e-5
    v=dict(zip(meta['cols'],a[:,1:].T,strict=True))
    strobe=v['wstb']-1.65
    edges=np.flatnonzero((strobe[:-1]<0)&(strobe[1:]>=0))
    words=[]
    for j in edges:
        w=t[j]-strobe[j]*(t[j+1]-t[j])/(strobe[j+1]-strobe[j])
        if w<=.02:
            continue
        row={'rise_ns':round(float(w),6)}
        for lane in ('dw','ew'):
            row[lane]=logic(np.interp(w-.02,t,v[lane+str(k)]) for k in range(20))
        words.append(row)
    rows=[]
    for i,level in enumerate(meta['levels']):
        start=30+20*i
        use=(t>=start+4)&(t<start+19.9)
        assert use.sum()>950
        for n,sign in [('inp',1),('inn',-1)]:
            assert abs(v[n][use]-(meta['cm']+sign*level/2000)).max()<1e-6
        row={'input_mV':level,'channels':{}}
        for j,cell in enumerate(replay.bench.sims.SAMPLERS):
            # RCS=1 captures on the same phase one cycle later. Use the
            # seven complete clock edges after the first three cycles.
            clocks=start+np.arange(6.,20.,2.)+(1+j*.25)%2+.025
            data=[logic(np.interp(clocks,t,v[key])) for key in (cell,'s'+str(j))]
            row['channels'][cell]=dict(slicer=data[0],capture=data[1])
        rows.append(row)
    return dict(samples=len(t),words=words,levels=rows)

def audit(src=None,n5=False):
    here=Path(__file__).resolve().parent
    root=here/('loaded_n5' if n5 else 'connected')
    gen,spef=replay.bind()
    for code,deck,meta in verify(n5):
        info=root/f'{code}.json'
        trace=root/f'{code}.txt.gz'
        report=root/f'{code}-score.json'
        if src:
            out=src/f'cm0.45-{code}'
            log=(out/'run.log').read_text()
            assert 'ngspice-46 done' in log and 'aborted' not in log
            assert deck==(out/'bench.cir').read_text()
            info.write_bytes((out/'inputs.json').read_bytes())
            trace.write_bytes(gzip.compress((out/'tran.txt').read_bytes(),mtime=0))
        data=replay.read(info)
        assert data['meta']==meta and data['image']==replay.read(here.parent/'max-FE_tt/inputs.json')['image']
        h=data['inputs']
        assert h['bench.py']==replay.bench.sha(root/'bench.py')
        assert h['bench.cir']==replay.sha(deck.encode()) and h['top_max.spef']==replay.sha(spef)
        for key in ('slicer.gds','slicer.rc.spice','vthdac.gds','vthdac.ext.spice','wrx_cap.ext.spice'):
            assert h[key]==replay.bench.sha(gen/key)
        raw=gzip.decompress(trace.read_bytes())
        score=dict(sha256=replay.sha(raw),**measure(raw,meta))
        if not n5:
            for row in score['levels']:
                for c in row['channels'].values():
                    assert c['slicer']==c['capture'] and '?' not in c['capture']
            if code==64:
                test,=[r for r in score['levels'] if r['input_mV']==90]
                assert test['channels']['e2']['capture']=='1010101'
                assert test['channels']['e3']['capture']=='1111111'
        if src:
            report.write_text(json.dumps(score,indent=2)+'\n')
        assert score==replay.read(report)
        print('A',code,'B',255-code,'WSTB rises',len(score['words']))
        for row in score['levels']:
            print(row['input_mV'],*(row['channels'][f'e{k}']['capture'] for k in range(4)))

if __name__=='__main__':
    n5='--n5' in sys.argv
    if n5: sys.argv.remove('--n5')
    if len(sys.argv)==3 and sys.argv[1]=='--capture':
        audit(Path(sys.argv[2]),n5)
    else:
        assert len(sys.argv)==1
        audit(n5=n5)
