"""Test the loop resistor independently of the follower on the wired PFD deck."""
import gzip,hashlib,io,json,sys,tempfile
import numpy as np
from ring_trial import build as rf,here,Path
sys.path.insert(0,str(here.parent/'peer'))
from wired_clock import crossings
if not __debug__:raise RuntimeError('assertions required')
def sha(b):return hashlib.sha256(b).hexdigest()
def inputs(key):
    variant,corner=key.split('-')
    assert variant in ('xr10','xr5','kx2')
    base=here.parent/'ring/runs'/('kx2L-'+corner)
    raw=(base/'tb.cir').read_bytes()
    control=json.loads((here.parent/'peer'/base.name/'result.json').read_text())['inputs']
    assert control['tb.cir']==sha(raw) and raw.count(b'tran 5p 300n')==1
    blobs={'tb.cir':raw.replace(b'tran 5p 300n',b'tran 5p 150n')}
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)/'rf'
        rf(d,corner,variant,320)
        blobs['inputs.json']=(json.dumps(dict(image=json.loads((d/'inputs.json').read_text())['image']),indent=2)+'\n').encode()
        blobs['pt_pll_ring.rc.spice']=(d/'pt_pll_ring.rc.spice').read_bytes()
    for k in ('cdr.rcfix.spice','ptrim.ext.spice','slicer.ext.spice'):
        v=gzip.decompress((here.parents[1]/'v10/wired-enable'/(k+'.gz')).read_bytes())
        assert sha(v)==control[k]
        blobs[k]=v
    return blobs

def score(key,source=None):
    blobs=inputs(key)
    dest=here/key
    if source:
        for name,b in blobs.items():assert (source/name).read_bytes()==b,name
        log=(source/'tb.cir.log').read_text()
        assert (source/'sim.exit').read_text().strip()=='0' and 'Simulation executed' in log
        assert 'aborted' not in log and 'Error:' not in log
        data=(source/'tran.txt').read_bytes()
    else:data=gzip.decompress((dest/'tran.txt.gz').read_bytes())
    names,=[l.split()[2:] for l in blobs['tb.cir'].decode().splitlines() if l.startswith('wrdata ')]
    a=np.loadtxt(io.BytesIO(data))
    if source:assert 'No. of Data Rows : '+str(len(a)) in log
    t=a[:,0]*1e9
    assert np.isfinite(a).all() and np.all(np.diff(t)>0) and abs(t[-1]-150)<.00001 and max(np.diff(t))<.0041
    x=dict(zip(names,a[:,1:].T,strict=True))
    r=dict(inputs={k:sha(v) for k,v in blobs.items()},trace=sha(data),rows=len(a),
           minimum_control_V=float(min(x['v(vctrl)'][t>=22])))
    for k,rail in [('ph0',2.95),('ckp0',3.3)]:
        y=x[f'v({k})']
        gaps=[]
        for ratio in (.3,.5,.7):
            edges=crossings(t,y,rail*ratio)
            post=edges[edges>=22]
            gaps.append(float(max(np.diff(np.r_[post,150]))) if len(post)>0 else None)
            if ratio==.5:
                late=post[post>=100]
                r[k]=dict(rises_ns=post.tolist(),MHz_last50=float(1000/np.mean(np.diff(late))) if len(late)>1 else None)
        r[k]['gaps_ns']=gaps
    if source:
        dest.mkdir()
        (dest/'tran.txt.gz').write_bytes(gzip.compress(data,mtime=0))
        (dest/'result.json').write_text(json.dumps(r,indent=2)+'\n')
    else:assert r==json.loads((dest/'result.json').read_text())
    for k in ('ph0','ckp0'):print(key,k,r[k]['gaps_ns'],r[k]['MHz_last50'],r['minimum_control_V'])

if __name__=='__main__':
    if sys.argv[1]=='build':
        files=inputs(sys.argv[2])
        d=Path(sys.argv[3])
        d.mkdir()
        for name,b in files.items():(d/name).write_bytes(b)
    elif sys.argv[1]=='archive':score(sys.argv[2],Path(sys.argv[3]))
    else:score(sys.argv[1])
