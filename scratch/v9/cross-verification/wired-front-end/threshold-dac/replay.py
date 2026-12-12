"""Recheck the extracted receiver threshold path and bound static trip points."""
from pathlib import Path
import gzip,hashlib,json,io,sys,tempfile
import numpy as np

if not __debug__:
    raise RuntimeError('Assertions required')
here=Path(__file__).resolve().parent
cross=here.parents[1]
wr=here.parents[4]/'projects/programmable_transceiver_platform/analog/wired_rx'
sys.path.insert(0,str(wr))
from alternating import bench
from check_routes import controls

def read(p):
    return json.loads(p.read_text())

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def score(raw,meta):
    d=np.loadtxt(io.BytesIO(raw))
    t=d[:,0]*1e9
    assert np.all(np.isfinite(d)) and np.all(np.diff(t)>0)
    assert t[0]<.01 and np.max(np.diff(t))<.016
    assert abs(t[-1]-30-6*len(meta['levels']))<1e-5
    cols=dict(zip(meta['cols'],d[:,1:].T,strict=True))
    values={k:[] for k in bench.sims.SAMPLERS}
    for i,mv in enumerate(meta['levels']):
        use=(t>=34+6*i)&(t<35.9+6*i)
        assert use.sum()>=120
        for name,sign in (('inp',1),('inn',-1)):
            assert np.max(abs(cols[name][use]-(meta['cm']+sign*mv/2000)))<1e-6
        for name,series in values.items():
            v=cols[name][use]
            series.append(1 if v.min()>2.6 else 0 if v.max()<.7 else None)
    transitions={}
    for j,name in enumerate(bench.sims.SAMPLERS):
        if j%2==0:
            continue
        opposite=[]
        unstable=[]
        for i,mv in enumerate(meta['levels']):
            # Sample at the two CKPj midpoints after at least a full clock.
            times=30+6*i+np.array([2.,4.])+(1+j*.25)%2+.025
            y=np.interp(times,t,cols[name])
            if min(y)<.7 and max(y)>2.6:
                opposite.append(mv)
            if np.any((y>=.7)&(y<=2.6)):
                unstable.append(mv)
        transitions[name]=dict(opposite_mV=opposite,intermediate_mV=unstable)
    bounds={}
    for name,bits in values.items():
        low=[v for v,b in zip(meta['levels'],bits) if b==0]
        high=[v for v,b in zip(meta['levels'],bits) if b==1]
        if not low or not high:
            # The n5 sweep adjusts edge comparators only. An untrimmed
            # data channel can already be transitioning at the first level.
            if name.startswith('d') and 'trims' in meta and not low and high:
                assert all(bit==1 for bit in bits[bits.index(1):]),(name,bits)
            else:
                assert len(set(bits))==1 and bits[0] in (0,1),(name,bits)
            bounds[name]=[max(low) if low else None,min(high) if high else None]
        else:
            assert max(low)<min(high),(name,bits)
            bounds[name]=[max(low),min(high)]
    return dict(samples=len(t),trip_bracket_mV=bounds,clock_samples=transitions,
                unsettled={k:v.count(None) for k,v in values.items() if None in v})

def bind():
    gen=wr/'generated'
    binding=read(cross/'wired-review/loop/binding.json')
    for stream in ('raw','filled'):
        layout=read(here/f'{stream}.json')
        assert layout['manifest']==binding['inputs']['chip/manifest.json']
        assert layout['stream']==(binding['release'] if stream=='filled' else binding['inputs']['chip/pt_chip_top.gds'])
        cap=layout['instances']['wrx_cap']
        master=read(wr.parents[1]/'verification/mod05/wired/pt_wrx_cap.json')
        assert cap['sha256']==master['gds_sha256']==bench.sha(here.parents[4]/master['gds'])
        assert not cap['deltas'] and cap['layers']==21 and cap['streamed']=='pt_wrx_cap'
        for name in ('slicer','vthdac'):
            inst=layout['instances'][name]
            assert not inst['deltas'] and inst['layers']>0
            assert inst['reference']==inst['streamed']=='pt_'+name
            assert inst['sha256']==bench.sha(gen/f'{name}.gds')
    spef=gzip.decompress((here/'top_max.spef.gz').read_bytes())
    assert sha(spef)==read(here.parent/'route-evidence.json')['top_max.spef']['spef_sha256']
    return gen,spef

def run(mode,source):
    gen,spef=bind()
    import importlib.util
    target=here/mode
    script=target/'bench.py'
    if source:
        target.mkdir(exist_ok=True)
        script.write_bytes((source/'bench.py').read_bytes())
    spec=importlib.util.spec_from_file_location('bench_variant',script)
    variant=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(variant)
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'top_max.spef'
        path.write_bytes(spef)
        route=variant.network(path)
        assert route==bench.network(path)
        controls(route,spef.decode())
    result={}
    cases={'trim':(0,255),'offset':(127,128)}.get(mode,(0,255,127,128))
    for code in cases:
        deck,meta=variant.deck(gen,route,code,.45)
        if mode in ('paired','trim','n5'):
            for k in range(2):
                assert {meta['select'][f'e{k}'],meta['select'][f'e{k+2}']}=={1,2}
        if source:
            work=source/f'cm0.45-{code}'
            target.mkdir(exist_ok=True)
            assert 'ngspice-46 done' in (work/'run.log').read_text()
            assert (work/'bench.cir').read_text()==deck
            (target/f'{code}.json').write_bytes((work/'inputs.json').read_bytes())
            (target/f'{code}.txt.gz').write_bytes(gzip.compress((work/'tran.txt').read_bytes(),mtime=0))
        record=read(target/f'{code}.json')
        assert record['meta']==meta and record['image']==read(here.parent/'max-FE_tt/inputs.json')['image']
        inputs=record['inputs']
        assert inputs['bench.py']==bench.sha(script) and inputs['bench.cir']==sha(deck.encode())
        assert inputs['top_max.spef']==sha(spef)
        for key in ('slicer.gds','vthdac.gds','vthdac.ext.spice','slicer.rc.spice' if mode in ('trim','rc','n5','offset') else 'slicer.ext.spice'):
            assert inputs[key]==bench.sha(gen/key)
        raw=gzip.decompress((target/f'{code}.txt.gz').read_bytes())
        result[str(code)]=dict(trace_sha256=sha(raw),**score(raw,meta))
    summary={}
    for name,sel in meta['select'].items():
        codes=['0','127','128','255']
        if sel==2:
            codes.reverse()
        summary[name]={}
        if mode!='offset':
            lo,hi=[result[c]['trip_bracket_mV'][name] for c in (codes[0],codes[-1])]
            assert None not in lo+hi
            summary[name]=dict(negative_mV=lo,positive_mV=hi)
        if mode!='trim':
            l,r=[result[c]['trip_bracket_mV'][name] for c in codes[1:3]]
            summary[name]['step_mV']=None if None in l+r else [r[0]-l[1],r[1]-l[0]]
    if mode=='rc':
        for code in ('127','128'):
            assert list(result[code]['trip_bracket_mV'].values())==[[None,-24]]*8
        for row in summary.values():
            assert row==dict(negative_mV=[-400,-300],positive_mV=[180,240],step_mV=None)
    if mode=='n5':
        assert meta['trims']=={f'e{k}':dict(n0=1,n1=0,n2=1) for k in range(4)}
        for row in summary.values():
            assert row['step_mV'] is not None
            assert row['negative_mV'][1]<=-250 and row['positive_mV'][0]>=250
        for code in ('127','128'):
            assert all(4<=len(v['opposite_mV'])<=5 for v in result[code]['clock_samples'].values())
    if mode=='trim':
        for k in range(4):
            name=f'e{k}'
            assert meta['trims'][name]==dict(n0=1,n1=k%2,n2=1)
            row=summary[name]
            assert row['negative_mV']==([-275,-250] if k%2 else [-300,-275])
            assert row['positive_mV']==[300,400]
    report=dict(bounds=summary,cases=result)
    path=target/'summary.json'
    if source:
        path.write_text(json.dumps(report,indent=2)+'\n')
    assert report==read(path)
    print(mode,summary)

if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--capture':
        run(sys.argv[2],Path(sys.argv[3]))
    else:
        assert len(sys.argv)==1
        for mode in ('alternating','paired','trim','rc','n5','offset'):
            run(mode,None)
