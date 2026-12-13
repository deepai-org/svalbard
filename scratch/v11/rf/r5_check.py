"""Rebuild the connected circuit, recompute signed diagnostics, check decoder controls."""
import gzip,hashlib,io,json,sys,tempfile,copy
from pathlib import Path
import numpy as np
from r5 import build,here
from r5_score import analyze,compare,decode,score,fit,iq
if not __debug__:raise RuntimeError('assertions required')
def verify(d,archive=False):
    meta=json.loads((d/'inputs.json').read_text())
    with tempfile.TemporaryDirectory() as td:
        fresh=Path(td)/'new'
        build(fresh,meta['stimulus'],meta['clock'])
        for p in fresh.iterdir():
            if archive or p.name in ('inputs.json','tb.cir','adc-control.spice','filter-adc-instances.spice'):
                assert p.read_bytes()==(d/p.name).read_bytes(),p
    if archive:
        log=(d/'tb.cir.log').read_text()
        assert (d/'sim.exit').read_text().strip()=='0' and 'ngspice-46 done' in log
        assert 'aborted' not in log and 'Error:' not in log
    data={}
    for key in ('tran.txt','analog.txt'):
        data[key]=(d/key).read_bytes() if archive else gzip.decompress((d/(key+'.gz')).read_bytes())
    result=analyze(meta,*[np.loadtxt(io.BytesIO(raw)) for raw in data.values()])
    result['hashes']={k:hashlib.sha256(v).hexdigest() for k,v in data.items()}
    if archive:
        dest=here/'evidence'/d.name
        dest.mkdir(exist_ok=True)
        for key,raw in data.items():(dest/(key+'.gz')).write_bytes(gzip.compress(raw,compresslevel=3,mtime=0))
        for name in ('inputs.json','tb.cir','adc-control.spice','filter-adc-instances.spice'):
            (dest/name).write_bytes((d/name).read_bytes())
        (dest/'metrics.json').write_text(json.dumps(result,indent=2)+'\n')
    else:assert result==json.loads((d/'metrics.json').read_text())
    print(d.name,result['failures'],[result['adc'][ch]['rises'] for ch in 'iq'])
    return result
def controls():
    t=np.arange(0,400,.05)
    x={'clk_'+ch:3.3*((t>=40)&((t-40)%25<12.5)) for ch in 'iq'}
    cases={}
    for mode,sign in [('plus',1),('minus',-1),('mute',0)]:
        # Derive the controls from real mixing, independently of the expected
        # signed phase in compare(). Project out the sum-frequency product.
        a=np.arange(0,200,.008)
        lo=2*np.pi*2.4*a
        rf=abs(sign)*np.sin(lo+sign*np.pi*.01*a)
        mixer=iq(fit(a,rf*np.sin(lo)),fit(a,-rf*np.cos(lo)))
        if sign:assert abs(mixer['q_minus_i_deg']-sign*90)<.01
        rows={}
        for ch in 'iq':
            angle=t*np.pi/100
            x[ch+'p']=1.65+.2*(abs(sign)*np.cos(angle+np.deg2rad(mixer[ch]['phase'])))
            x[ch+'n']=3.3-x[ch+'p']
            for bank,offset in [('a',40),('b',65)]:
                suffix='' if bank=='a' else 'b'
                x[f'x{ch}.sample_{bank}']=3.3*((t>=offset)&((t-offset)%50<6))
                x[ch+'_done'+suffix]=3.3*((t>=offset+37)&((t-offset-37)%50<5))
                x[ch+'_overload'+suffix]=t*0
                sample_time=offset+6+50*np.floor((t-offset-50)/50)
                y=np.interp(sample_time,t,x[ch+'p']-x[ch+'n'])
                word=np.rint(500*y).astype(int)-(16 if bank=='a' else 14)
                for j in range(10):x[f'{ch}_code{suffix}{j}']=3.3*((word>>j)&1)
            rows[ch]=decode(t,x,ch)
        r=score(rows)
        assert not r['failures']
        for name in ('mixer','filter','adc_pin'):r[name]=r['tones']['input_V']
        r.update(clock='control',stimulus=mode,rf_peak_V=.028284*abs(sign))
        cases[mode]=r
    assert not compare(cases)['failures']
    for mode in ('plus','minus'):
        bad=copy.deepcopy(cases)
        bad[mode]['tones']['code']['q_minus_i_deg']*=-1
        assert mode+' code phase' in compare(bad)['failures']
    bad=copy.deepcopy(cases)
    bad['mute']['tones']['code']['i']['peak']=500
    assert 'plus code i below or at mute' in compare(bad)['failures']
    for k in ['clk_i','i_done','i_overload','i_code0']:
        y=dict(x)
        y[k]=t*0+({'i_overload':3.3,'i_code0':1.5}.get(k,0))
        assert score(dict(rows,i=decode(t,y,'i')))['failures']
    print('Signed code, bank offset, both phases, mute, stopped clock, missing DONE, overload and ambiguous-bit controls passed')
if __name__=='__main__':
    controls()
    if len(sys.argv)==3 and sys.argv[1]=='--archive':verify(Path(sys.argv[2]),True)
    elif len(sys.argv)==2:
        results={s:verify(here/'evidence'/('r5-'+sys.argv[1]+'-'+s)) for s in ('plus','minus','mute')}
        print(json.dumps(compare(results),indent=2))
