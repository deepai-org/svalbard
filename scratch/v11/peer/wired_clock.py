"""Independent readback of A's wired keeper screen. No rerun or device changes."""
from pathlib import Path
import gzip,hashlib,io,json,re,sys
import numpy as np
here=Path(__file__).resolve().parent
if not __debug__:raise RuntimeError('assertions required')
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def crossings(t,v,level):
    ix=np.flatnonzero((v[:-1]<level)&(v[1:]>=level))
    return t[ix]+(level-v[ix])*np.diff(t)[ix]/np.diff(v)[ix]
def screen(t,v,level):
    r=crossings(t,v,level)
    post=r[r>=22]
    late=r[r>=250]
    gaps=[]
    for factor in (.6,1.,1.4):
        e=crossings(t,v,factor*level)
        gaps.append(float(max(np.diff(e[e>=22]))))
    return dict(max_gaps_30_50_70_ns=gaps,threshold_V=level,rises=int(len(r)),rises_from_22ns=len(post),first_ns=float(post[0]),last_ns=float(r[-1]),
                span_ns=float(post[-1]-post[0]),max_gap_ns=float(max(np.diff(post))),
                late_MHz=float(1000*(len(late)-1)/(late[-1]-late[0])),rising_ns=np.round(r,6).tolist())
def inspect(corner,root,archive):
    dest=here/('baseL-tt' if corner=='baseline' else 'kx2L-'+corner)
    if root:
        d=Path(root)/dest.name
        circuit=(d/'tb.cir').read_text()
        rows,=re.findall(r'No. of Data Rows\s*:\s*(\d+)',(d/'tb.cir.log').read_text())
        names,=re.findall(r'^wrdata tran.txt (.*)$',circuit,re.M)
        keys=names.split()
        assert not {'v(lock)','v(fbck)'}&set(keys)
        assert all(s in circuit.splitlines() for s in ['VDD vdd 0 3.3','VREG vreg 0 2.95','VEN ens 0 PWL(0 0 10n 0 22n 3.3)','VENR ensr 0 PWL(0 0 10n 0 22n 2.95)','VPFD pfd 0 3.3','tran 5p 300n 0 4p uic'])
        assert '.ic v(vctrl)=1.1427 ' in circuit
        md={k:digest(d/k) for k in ['tb.cir','tran.txt','pt_pll_ring.rc.spice','ptrim.ext.spice','slicer.ext.spice','cdr.rcfix.spice']}

        idx=[0]+[keys.index('v('+k+')')+1 for k in ('ph0','ckp0','holdp','vctrl')]
        data=b''.join(b' '.join(line[i] for i in idx)+b'\n' for line in map(bytes.split,(d/'tran.txt').read_bytes().splitlines()))
        assert data.count(b'\n')==int(rows)
    else:
        data=gzip.decompress((dest/'clock.txt.gz').read_bytes())
        md=json.loads((dest/'result.json').read_text())['inputs']
    ring='pt_pll_ring.rc.spice'
    if corner=='baseline':
        assert md[ring]=='788b33e8dcfd7a4c09e4c87dbd7c0b4caf5d2afb97e7be0c628c8e3605a9c80e'
        keeper=json.loads((here/'kx2L-tt/result.json').read_text())['inputs']
        assert set(md)==set(keeper) and {key for key in md if md[key]!=keeper[key]}=={ring,'tran.txt'}
    else:
        assert md[ring]=='3c62caf1f511ecddd33f123abc79b5d3c436eaad4d68e421fa5b6df23a54bcdf'
    a=np.loadtxt(io.BytesIO(data))
    t=a[:,0]*1e9
    assert np.isfinite(a).all() and abs(t[-1]-300)<.00001 and t[0]<.01 and np.all(np.diff(t)>=0)
    result=dict(inputs=md,subset_sha256=hashlib.sha256(data).hexdigest(),length=len(t),
                ph0=screen(t,a[:,1],2.95/2),ckp0=screen(t,a[:,2],3.3/2),
                hold_max_after_22_V=float(max(a[t>=22,3])),vctrl_at_ns=np.interp([100,200,300],t,a[:,4]).tolist())
    if archive:
        dest.mkdir(exist_ok=True)
        (dest/'clock.txt.gz').write_bytes(gzip.compress(data,mtime=0))
        (dest/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    else:assert result==json.loads((dest/'result.json').read_text())
    for name in ('ph0','ckp0'):
        row=result[name]
        print(corner,name,*[round(row[k],3) for k in ['rises','rises_from_22ns','first_ns','last_ns','max_gap_ns','late_MHz']])
if __name__=='__main__':
    for c in ('tt','ss','baseline','ffa'):inspect(c,sys.argv[1] if len(sys.argv)>1 else None,'--archive' in sys.argv)
