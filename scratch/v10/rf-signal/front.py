"""Isolate the RX front end at a fixed 1 pF per mixer output."""
from pathlib import Path
import gzip,io,json,re,sys,tempfile
import numpy as np
from receive import build,digest
from stages import off,iq,phasor

def generate(out,lo,tone,mode,trim="0"):
    end={'pilot':4,'screen':850,'settled':1850}[mode]
    start=1000 if mode=='settled' else 0
    build(out,lo,tone,'op')
    meta=json.loads((out/'inputs.json').read_text())
    nodes=[n for n in meta['analog_nodes'] if not n.endswith('_rcv') and '_INJ_' not in n]
    head,rest=(out/'tb.cir').read_text().split('.include adc_i.ext.spice')
    assert trim in ("0","-0.5","-1","-1.5","-2") and (lo!="ideal" or trim=="0")
    if lo!="ideal":
        peak=2*10**(float(trim)/20)
        head,count=re.subn(r'(?m)^(VS[iq][pn] .+ sin\(0 -?)2\.0 ',lambda m:m[1]+str(peak)+' ',head)
        assert count==4
    if start:
        assert head.count('Bs s 0 V=')==1
        head=head.replace('Bs s 0 V=','Bs s 0 V=(time>1u)*')
    assert 'Vss VSS 0 0' in (out/'adc-control.spice').read_text()
    vec=' '.join(f'v({n})' for n in nodes)
    caps=''.join(f'Cload{k} {n} 0 1p\n' for k,n in enumerate(nodes) if n.endswith('_drv'))
    assert caps.count('Cload')==4
    deck=head+'Vss VSS 0 0\n'+caps+f""".save {vec}
.control
set num_threads=1
set wr_singlescale
option interp
tran 8p {end}n {start}n 8p
wrdata tran.txt {vec}
quit
.endc
.end
"""
    (out/'tb.cir').write_text(deck)
    meta.update(trim_dB=trim,phase=mode,analog_nodes=nodes,codes={},start=start,end=end,load_pF=1)
    meta['hashes'].update({'front.py':digest(Path(__file__).read_bytes()),'tb.cir':digest(deck.encode())})
    (out/'inputs.json').write_text(json.dumps(meta,indent=2)+'\n')

def measure(src,raw):
    m=json.loads((src/'inputs.json').read_text())
    data=np.loadtxt(io.BytesIO(raw))
    t=data[:,0]*1e9-m['start']
    assert np.isfinite(data).all() and abs(t[0])<.01 and abs(t[-1]+m['start']-m['end'])<.01
    assert min(np.diff(t))>0 and max(np.diff(t))<.01041
    x=dict(zip(m['analog_nodes'],data[:,1:].T,strict=True))
    if m['phase']=='pilot':return {name:float(np.ptp(v)) for name,v in x.items()}
    grid=240+.008*np.arange(75000)
    bb=[x[f'BB{c}_RX_P_drv']-x[f'BB{c}_RX_N_drv'] for c in 'IQ']
    def dominant(v):
        spectrum=np.abs(np.fft.rfft(np.interp(grid,t,v)))
        return int(np.argmax(spectrum[1:25]))+1
    return dict(peak_bin=[dominant(v) for v in bb],switches=off(t,x),rf_peak_V=abs(phasor(t,x['s'],2400+5*m['sense'])),
                lo=iq(t,x['lip']-x['lin'],x['lqp']-x['lqn'],2400),
                mixer=iq(t,*bb,5))

def verify(src,archive=False):
    meta=json.loads((src/'inputs.json').read_text())
    spec=[meta[k] for k in ('lo','stimulus','phase','trim_dB')]
    with tempfile.TemporaryDirectory() as tmp:
        ref=Path(tmp)/'deck'
        generate(ref,*spec)
        for f in ref.iterdir():
            if archive or f.name in ('inputs.json','tb.cir'):
                assert f.read_bytes()==(src/f.name).read_bytes(),f
    if archive:
        assert (src/'sim.exit').read_text().strip()=='0'
        assert 'No. of Data Rows' in (src/'tb.cir.log').read_text()
        raw=(src/'tran.txt').read_bytes()
    else:
        raw=gzip.decompress((src/'tran.txt.gz').read_bytes())
    result=measure(src,raw)
    result['sha256']=digest(raw)
    if archive:
        dest=Path(__file__).resolve().parent/'evidence'/('front-'+'-'.join(spec))
        dest.mkdir()
        for name in ['tb.cir','inputs.json']:(dest/name).write_bytes((src/name).read_bytes())
        (dest/'tran.txt.gz').write_bytes(gzip.compress(raw,compresslevel=3,mtime=0))
        (dest/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    else:assert json.loads((src/'report.json').read_text())==result
    return result

if __name__=='__main__':
    if len(sys.argv)<=3:print(json.dumps(verify(Path(sys.argv[-1]),'--archive' in sys.argv),indent=2))
    else:generate(Path(sys.argv[1]),*sys.argv[2:])
