"""Check the loaded threshold experiment at the slicer and capture pins."""
import gzip
import io
import json
from pathlib import Path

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

def audit(src=None,n5=False,mid_only=False):
    here=Path(__file__).resolve().parent
    root=here/('loaded_n5' if n5 else 'connected')
    gen,spef=replay.bind()
    for code,deck,meta in verify(n5):
        if mid_only and code not in (127,128):
            continue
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
        if n5 and code in (0,255):
            assert [r['input_mV'] for r in score['levels']]==[-400,-250,0,250,400]
            for j in range(4):
                name=f'e{j}'
                dac='A' if j<2 else 'B'
                expected='01111' if meta['codes'][dac]==0 else '00001'
                for row,bit in zip(score['levels'],expected,strict=True):
                    assert row['channels'][name]==dict(slicer=bit*7,capture=bit*7)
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

def decisions(score,cell):
    levels=score['levels']
    assert [r['input_mV'] for r in levels]==sorted({r['input_mV'] for r in levels})
    at_pin={r['input_mV']:r['channels'][cell]['capture'] for r in levels}
    assert all(len(value)==7 and set(value)<={'0','1','?'} for value in at_pin.values())
    low=[v for v,b in at_pin.items() if b=='0000000']
    high=[v for v,b in at_pin.items() if b=='1111111']
    mixed=[v for v,b in at_pin.items() if '0' in b and '1' in b]
    intermediate=[v for v,b in at_pin.items() if '?' in b]
    return dict(last_low=max(low,default=None),first_high=min(high,default=None),
                mixed=mixed,intermediate=intermediate)

def midscale():
    root=Path(__file__).resolve().parent/'loaded_n5'
    results={}
    for j in range(4):
        name=f'e{j}'
        ordered=[127,128] if j<2 else [128,127]
        lo,hi=[decisions(replay.read(root/f'{k}-score.json'),name) for k in ordered]
        result={'127':lo,'128':hi,'step_interval_mV':None}
        if all(r['last_low'] is not None and r['first_high'] is not None
               and r['last_low']<r['first_high'] for r in (lo,hi)):
            result['step_interval_mV']=[hi['last_low']-lo['first_high'],hi['first_high']-lo['last_low']]
        results[name]=result
    print(json.dumps(results,indent=2))
    return results

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--capture',type=Path)
    parser.add_argument('--n5',action='store_true')
    parser.add_argument('--mid-only',action='store_true')
    args=parser.parse_args()
    if args.mid_only and not args.n5:parser.error('--mid-only requires --n5')
    audit(args.capture,args.n5,args.mid_only)
    if args.n5:
        report=midscale()
        out=Path(__file__).resolve().parent/'loaded_n5/midscale.json'
        if args.capture:out.write_text(json.dumps(report,indent=2)+'\n')
        assert report==replay.read(out)
