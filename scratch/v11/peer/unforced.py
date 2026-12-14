"""Three-corner wired PFD loop, DC start without precharge, using the new floor extraction."""
from pathlib import Path
import gzip,hashlib,io,json,sys,tempfile
import numpy as np
from wired_clock import crossings
if not __debug__:raise RuntimeError('assertions required')
here=Path(__file__).resolve().parent
corner=sys.argv[-1] if sys.argv[-1] in ('tt','ss','ff') else 'ff'
restart='--restart' in sys.argv
stop=800 if restart else (1200 if '--long' in sys.argv else 350)
base='kx2L-'+('ffa' if corner=='ff' else corner)
target=here/(corner+'-unforced'+('-restart' if restart else '-long' if stop==1200 else ''))
def sha(data):return hashlib.sha256(data).hexdigest()

def inputs():
    control=json.loads((here/base/'result.json').read_text())['inputs']
    src=(here.parent/'ring/runs'/base/'tb.cir').read_bytes()
    assert sha(src)==control['tb.cir']
    lines=[]
    for line in src.decode().splitlines():
        if line.startswith(('.ic ','VPC ','VPRE ','SPRE ','.model swpre ')):continue
        if restart:
            if line.startswith(('VEN ','VENR ')):
                rail='3.3' if line.startswith('VEN ') else '2.95'
                assert line.endswith(f'22n {rail})')
                line=line[:-1]+f' 180n {rail} 182n 0 200n 0 212n {rail})'
            if line.startswith('IRB '):
                assert line.endswith('10.1n 10u)')
                line=line[:-1]+' 180n 10u 180.1n 0 200n 0 200.1n 10u)'
            if line.startswith('VVEN '):line='VVEN ven 0 0'
        if line.startswith('.option method='):line='.option method=gear maxord=2 reltol=2e-3 vntol=1e-5 abstol=1e-10'
        if line.startswith(('.save ','wrdata ')):line+=' v(enr) v(xpll.xhf.q.t3) v(xpll.xhf.enb.t11) v(xpll.a_9000_79468#) v(fbck) v(lock) v(refp)'
        lines.append(line.replace('.options klu','.options sparse').replace(' 300n 0 4p uic',f' {stop}n 0 4p'))
        if line=='set wr_singlescale':lines.append('set numdgt=13')
    files={'tb.cir':('\n'.join(lines)+'\n').encode()}
    image=json.loads((here.parent/'rf/evidence/long16/inputs.json').read_text())['image']
    files['inputs.json']=(json.dumps(dict(image=image),indent=2)+'\n').encode()
    ring='pt_pll_ring.rc.spice'
    for k in ('cdr.rcfix.spice','ptrim.ext.spice','slicer.ext.spice',ring):
        path=here.parent/'floor/vf.rc.spice.gz' if k==ring else here.parents[1]/'v10/wired-enable'/(k+'.gz')
        files[k]=gzip.decompress(path.read_bytes())
        assert sha(files[k])==('fb6d1fbc82aa83f07d0f3ad6e83ff3a6ad2ab43cad9e58b1ccf1833a44ad268d' if k==ring else control[k])
    return files

def measure(raw,files):
    a=np.loadtxt(io.BytesIO(raw))
    t=a[:,0]*1e9
    assert t[0]<.0001 and abs(t[-1]-stop)<.0001 and np.isfinite(a).all()
    assert min(np.diff(t))>0 and max(np.diff(t))<.0041
    names,=[line.split()[2:] for line in files['tb.cir'].decode().splitlines() if line.startswith('wrdata ')]
    x=dict(zip(names,a[:,1:].T,strict=True))
    r=dict(rows=len(t),max_step_ps=float(max(np.diff(t))*1000),trace=sha(raw),inputs={k:sha(b) for k,b in files.items()})
    edges={}
    for name,rail in [('ph0',2.95),('ckp0',3.3),('fbck',2.95),('refp',2.95)]:
        y=x[f'v({name})']
        e=crossings(t,y,rail/2)
        e=edges[name]=e[e>=10]
        late=e[e>=stop-100]
        periods=np.diff(e)
        abrupt=np.flatnonzero(periods[1:-1]>2*np.maximum(periods[:-2],periods[2:]))+1
        r[name]=dict(edges_ns=e.tolist(),observed_ns=float(t[-1]-e[0]) if len(e) else 0.,
                     max_gap_including_tail_ns=float(max(np.diff(np.r_[e,t[-1]]))) if len(e) else None,
                     gaps_over_5ns=int(sum(periods>5)),isolated_after_ns=e[abrupt].tolist(),
                     last100_MHz=float(1000/np.mean(np.diff(late))) if len(late)>1 else None)
        if restart:
            for label,start,end in [('before',10,180),('after',212,stop)]:
                edges_in=e[(e>=start)&(e<=end)]
                r[name][label]=dict(first_ns=float(edges_in[0]) if len(edges_in) else None,
                    duration_ns=float(end-edges_in[0]) if len(edges_in) else 0.,
                    gap_ns=float(max(np.diff(np.r_[edges_in,end]))) if len(edges_in) else None)
            r[name]['off_edges']=e[(e>=190)&(e<200)].tolist()
    r['division_last100']=np.diff(np.searchsorted(edges['ph0'],edges['fbck'][edges['fbck']>=stop-100])).tolist()
    for n in ('enr','ribias','holdp','xpll.xhf.q.t3','xpll.xhf.enb.t11','xpll.a_9000_79468#','lock','vctrl',*[f'xpll.xring.o{i}.t0' for i in range(8)]):
        y=x[f'v({n})']
        r[n]=dict(initial=float(y[0]),minimum_after22=float(min(y[t>=22])),maximum_after22=float(max(y[t>=22])),end=float(y[-1]))
    return r

def verify(d=None):
    files=inputs()
    if d:
        for k,b in files.items():assert b==(d/k).read_bytes(),k
        log=(d/'tb.cir.log').read_text()
        assert (d/'sim.exit').read_text().strip()=='0' and 'Simulation executed' in log and 'aborted' not in log and 'Error:' not in log
        raw=(d/'tran.txt').read_bytes()
    else:raw=gzip.decompress((target/'tran.txt.gz').read_bytes())
    r=measure(raw,files)
    if d:
        assert 'No. of Data Rows : '+str(r['rows']) in log
        target.mkdir()
        (target/'tran.txt.gz').write_bytes(gzip.compress(raw,compresslevel=2,mtime=0))
        (target/'metrics.json').write_text(json.dumps(r,indent=2)+'\n')
    else:assert r==json.loads((target/'metrics.json').read_text())
    for name in ('ph0','ckp0','refp','fbck'):print(name,{k:v for k,v in r[name].items() if k!='edges_ns'})
    print(r['division_last100'],r['lock'],r['vctrl'])
if __name__=='__main__':
    if len(sys.argv)==1 or sys.argv[1] in ('tt','ss','ff','--long','--restart'):verify()
    elif sys.argv[1]=='archive':verify(Path(sys.argv[2]))
    elif sys.argv[1]=='build':
        d=Path(sys.argv[2])
        d.mkdir()
        for k,b in inputs().items():(d/k).write_bytes(b)
    else:raise ValueError('expected archive or build')
