from pathlib import Path
import json,numpy as np,hashlib,sys,shutil
import check_eye
src=Path(sys.argv[1])
dst=Path('/tmp/v9b-publish-main/scratch/v9/cross-verification/wired-front-end')/src.name
sl,=(src/'runs').glob('sl_*.npz')
res,=(src/'runs').glob('*/result.json')
raw=res.parent/'fe.txt'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
r=json.loads(res.read_text())
for f,h in json.loads((src/'inputs.json').read_text())['inputs'].items():assert sha(Path(f))==h
data=np.loadtxt(raw)
assert np.isfinite(data).all() and np.all(np.diff(data[:,0])>0)
with np.load(sl) as f:
    ui=f['ui']
    t=1.2*(381*ui)+np.arange(381*64)*ui/64
    assert t[-1]<data[-1,0]
    for key,i in [('p',5),('n',6)]:np.testing.assert_allclose(f[key],np.interp(t,data[:,0],data[:,i]),rtol=0,atol=1e-10)
(dst/res.parent.name).mkdir(exist_ok=True,parents=True)
shutil.copyfile(res,dst/res.parent.name/res.name)
for f in [sl,src/'inputs.json']:shutil.copyfile(f,dst/f.name)
for f in ['route_fe.py','check_eye.py']:assert sha(Path(f))==sha(dst.parent/f)
assert check_eye.check(dst)==check_eye.check(src/'runs')
(dst/'eye.json').write_text(json.dumps(check_eye.check(dst),indent=2)+'\n')
(dst/'source.sha256').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in [raw,res.parent/'tb.cir',sl]))
