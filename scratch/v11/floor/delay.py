"""Bound the isolated gate delay for a reset-switched floor C at two assumed loads."""
import gzip,hashlib,io,json,subprocess,sys,tempfile
from pathlib import Path
import numpy as np
from load import here,assess
if not __debug__:raise RuntimeError('assertions required')
def sha(b):return hashlib.sha256(b).hexdigest()
def build(d,c):
    src=here/('dc300-'+c)
    assess(src)
    dc=json.loads((src/'inputs.json').read_text())
    lines=(src/'tb.cir').read_text().splitlines()
    text=['* Reset switch on VFG. Fixed 0.8 V at follower source.',*lines[1:6],'Vctrl vc 0 0.8']
    names=[]
    cases=[]
    for rail,v in dc['rails']:
        if rail not in ('low','wired'):continue
        for ff in (1,25):
            label=rail+str(ff)
            cases.append([label,v])
            text.extend([f'Vs{label} r{label} 0 {v}',f'Ven{label} en{label} 0 PWL(0 {v} 10n {v} 10.3n 0)',
                         f'Rfb{label} r{label} g{label} 300k',
                         f'Xd1{label} g{label} g{label} m{label} 0 nfet_03v3 w=2u l=2u',
                         f'Xd2{label} m{label} m{label} 0 0 nfet_03v3 w=2u l=2u',
                         f'Xdis{label} g{label} en{label} 0 0 nfet_03v3 w=1u l=0.28u',
                         f'Cp{label} g{label} 0 {ff}f',
                         f'Vd{label} r{label} d{label} 0',
                         f'Xfol{label} d{label} g{label} vc 0 nfet_03v3 w=8u l=1u'])
            names.extend([f'v(g{label})',f'i(Vd{label})'])
    text.extend(['.control','set numdgt=13','set wr_singlescale','tran 25p 110n 0 25p',
                 'wrdata tran.txt '+' '.join(names),'quit','.endc','.end'])
    deck=('\n'.join(text)+'\n').encode()
    d.mkdir()
    (d/'tb.cir').write_bytes(deck)
    (d/'inputs.json').write_text(json.dumps(dict(image=dc['image'],corner=c,cases=cases,sha=sha(deck)),indent=2)+'\n')

def score(c,source=None):
    target=here/('delay-'+c)
    d=source or target
    with tempfile.TemporaryDirectory() as td:
        fresh=Path(td)/'d'
        build(fresh,c)
        for p in fresh.iterdir():assert p.read_bytes()==(d/p.name).read_bytes()
    if source:
        log=(d/'tb.cir.log').read_text()
        assert 'ngspice-46 done' in log and 'Error:' not in log and 'aborted' not in log
        assert (d/'sim.exit').read_text().strip()=='0'
        data=(d/'tran.txt').read_bytes()
    else:data=gzip.decompress((d/'tran.txt.gz').read_bytes())
    a=np.loadtxt(io.BytesIO(data))
    t=a[:,0]*1e9-10.15
    assert a.shape[1]==9 and np.isfinite(a).all() and np.all(np.diff(t)>0) and max(np.diff(t))<.02501 and t[-1]>99
    result=dict(trace=sha(data))
    for i,(case,v) in enumerate(json.loads((d/'inputs.json').read_text())['cases']):
        g,amps=a[:,1+2*i:3+2*i].T
        u=amps*1e6
        assert 0<g[0]<.1 and u[0]<.001 and u[-1]>1 and np.ptp(u[t>90])<.001
        r=dict(reset_gate_V=float(g[0]),reset_bias_uA=float((v-g[0])/0.3),final_uA=float(u[-1]))
        for key,level in [('first_1uA_ns',1),('first_90pct_ns',.9*u[-1])]:
            j=np.flatnonzero((t>0)&(u>=level))[0]
            r[key]=float(np.interp(level,u[j-1:j+1],t[j-1:j+1]))
        result[case]=r
        print('delay',c,case,*(round(x,3) for x in r.values()))
    if source:
        target.mkdir()
        for k in ('tb.cir','inputs.json'):(target/k).write_bytes((d/k).read_bytes())
        (target/'tran.txt.gz').write_bytes(gzip.compress(data,mtime=0))
        (target/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    else:assert result==json.loads((target/'result.json').read_text())
if __name__=='__main__':
    for c in ('tt','ss','ff'):
        if len(sys.argv)==1:score(c)
        else:
            d=Path(sys.argv[1])/('delay-'+c)
            build(d,c)
            subprocess.run(['bash',here.parent/'rf/ac.sh',d],check=True)
            score(c,d)
