"""Measure timing sensitivity of the loaded sampler outputs at midscale."""
import argparse,gzip,hashlib,io,json,re
from pathlib import Path
import numpy as np
from score_capture import logic
from replay import read,bench

here=Path(__file__).resolve().parent
root=here/'loaded_n5'

def check(code):
    meta=read(root/f'{code}.json')['meta']
    data=read(root/f'{code}-score.json')
    raw=gzip.decompress((root/f'{code}.txt.gz').read_bytes())
    assert hashlib.sha256(raw).hexdigest()==data['sha256']
    a=np.loadtxt(io.BytesIO(raw))
    t=a[:,0]*1e9
    spef=gzip.decompress((here/'top_max.spef.gz').read_bytes()).decode()
    assert '*C_UNIT 1 PF' in spef
    result={}
    for j,name in enumerate(bench.sims.SAMPLERS):
        index,=re.findall(r'^(\*\d+) SLS\['+str(j)+r'\]$',spef,re.M)
        cap,=re.findall(r'^\*D_NET '+re.escape(index)+r' (.*)',spef,re.M)
        edge=1.025+j*.25+np.arange(125)*2
        late=np.concatenate([edge[(edge>=s+6)&(edge<s+20)] for s in range(30,250,20)])
        assert len(late)==77
        def observed(key,offset_ps):
            values=np.interp(late+offset_ps*.001,t,a[:,1+meta['cols'].index(key)])
            return logic(values)
        base=observed(name,0)
        sink='s'+str(j)
        assert '?' not in base
        for key,pin in [(name,'slicer'),(sink,'capture')]:
            assert observed(key,0)==''.join(row['channels'][name][pin] for row in data['levels'])
        samples={}
        for offset in (-200,-100,-50,0,50,100,200):
            out=observed(sink,offset)
            samples[str(offset)]=dict(intermediate=out.count('?'),
                opposite=sum(x!=y and y!='?' for x,y in zip(base,out)))
        result[name]=dict(sls_pF=float(cap),observations=samples)
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--capture',action='store_true')
    args=parser.parse_args()
    result={str(n):check(n) for n in (127,128)}
    for k,expected in [('127',18),('128',24)]:
        for name,row in result[k].items():
            obs=row['observations']
            assert obs['0']==dict(intermediate=expected if name=='e0' else 0,opposite=0)
            assert obs['200']==dict(intermediate=0,opposite=0)
    output=root/'timing.json'
    if args.capture:output.write_text(json.dumps(result,indent=2)+'\n')
    assert read(output)==result
    print('42/154 E0 observations intermediate at the nominal clock edge')
