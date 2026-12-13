"""Check full stiff-ramp traces and the POR RTL checks without assuming SPICE exit implies completion."""
import gzip,hashlib,io,json,mmap,subprocess,sys,tempfile
from pathlib import Path
import numpy as np
from supply import build,project,here
if not __debug__:raise RuntimeError('assertions required')
out=here/'evidence/power'
def verify(d,c,r,archive):
    dest=out/d.name
    with tempfile.TemporaryDirectory() as tmp:
        fresh=Path(tmp)/'deck'
        build(fresh,c,r)
        for p in fresh.iterdir():assert p.read_bytes()==(d/p.name).read_bytes(),p
    if archive:
        assert (d/'sim.exit').read_text().strip()=='0'
        log=(d/'tb.cir.log').read_text()
        assert 'ngspice-46 done' in log and 'aborted' not in log and 'Error:' not in log
        data=(d/'tran.txt').read_bytes()
    else:data=gzip.decompress((dest/'tran.txt.gz').read_bytes())
    a=np.loadtxt(io.BytesIO(data))
    t=a[:,0]*1e6
    assert a.shape[1]==7 and np.isfinite(a).all()
    assert t[0]==0 and abs(t[-1]-20)<1e-8 and np.all(np.diff(t)>0) and max(np.diff(t))<=.005001
    assert np.max(abs(a[:,1::2]-3.3*np.minimum(t/r,1)[:,None]))<1e-7
    pk=np.max(-a[:,2::2],axis=0)
    assert np.all(pk>0)
    report=dict(sha256=hashlib.sha256(data).hexdigest(),peak_A=pk.tolist(),
                final_A=(-a[-1,2::2]).tolist(),rise_us=r,slew_V_us=3.3/r)
    if archive:
        dest.mkdir(parents=True,exist_ok=True)
        for name in ['inputs.json','tb.cir']:(dest/name).write_bytes((d/name).read_bytes())
        (dest/'tran.txt.gz').write_bytes(gzip.compress(data,mtime=0))
    print(c,r,pk)
    return report
def check(root=None):
    data={}
    for c in ('tt','fastslow','ss'):
        for r in (12,11,1):
            key=f'edge-{c}-{r}'
            data[key]=verify((root or out)/key,c,r,root is not None)
        # Gross trigger discriminator for these benches only, not a die rating.
        assert min(data[f'edge-{c}-1']['peak_A'])>.1
        assert max(max(data[f'edge-{c}-{r}']['peak_A']) for r in (11,12))<.001
    return data
def inventory(root):
    expected={'rf':'93f0647b83e34f9ae1780d938258c97acc54cbb17207694a9805a412ab5be673',
              'wired':'67dd90ed358ef922c1458919d703690c8a210e3614363bb5b87cb9808710c7a8'}
    for chip,digest in expected.items():
        with (root/('pt_'+chip)/'v9/pt_chip_top.gds').open('rb') as f:
            with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
                assert hashlib.sha256(m).hexdigest()==digest
                for cell in ['dvdd','dvss','cor']:
                    name=b'gf180mcu_fd_io__'+cell.encode()+b'$1'
                    name+=b'\0'*(len(name)%2)
                    assert m.find((len(name)+4).to_bytes(2,'big')+b'\x12\x06'+name)>=0
        print(chip,digest)
if __name__=='__main__':
    archive='--archive' in sys.argv
    root=Path(sys.argv[sys.argv.index('--archive')+1]) if archive else None
    if '--release' in sys.argv:inventory(Path(sys.argv[sys.argv.index('--release')+1]))
    result=check(root)
    metrics=out/'metrics.json'
    if archive:metrics.write_text(json.dumps(result,indent=2)+'\n')
    else:assert result==json.loads(metrics.read_text())
    for n,marker in [('path','POR_PATH_CHECK_PASS'),('bypass','POR_BYPASS_CHECK_PASS')]:
        name='por-'+n+'.log'
        if archive:
            data=(root/name).read_bytes()
            assert marker.encode() in data
            (out/name).write_bytes(data)
        if '--rtl' in sys.argv:
            data=subprocess.check_output([sys.executable,'-B',project/'verification'/('check_por_'+n+'.py')],cwd=project,stderr=subprocess.STDOUT)
            assert data==(out/name).read_bytes()
        assert marker in (out/name).read_text()
