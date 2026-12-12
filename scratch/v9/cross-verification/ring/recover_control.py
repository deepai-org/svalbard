"""Collect a complete trace if the Docker CLI timed out but its simulator continued."""
from pathlib import Path
import hashlib,json,subprocess,sys,time
import numpy as np
root=Path(__file__).resolve().parent
case=sys.argv[1]
assert case in ['old-rc','signed-rc']
work=root/'startup'/case
log=root/('rc.log' if case=='old-rc' else 'signed-rc.log')
script=root/('start_test.py' if case=='old-rc' else 'signed_rc.py')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def running():
    ids=subprocess.check_output(['docker','ps','-q'],text=True).split()
    if not ids:return []
    containers=json.loads(subprocess.check_output(['docker','inspect',*ids]))
    return [x for x in containers if any(m['Source']==str(work) for m in x['Mounts'])]
container,=running()
base=json.loads((root/'startup/new-rc/startup.json').read_text())
assert container['Image']==base['image']
paths=[script,work/'tb.cir',*work.glob('*.spice')]
inputs={p.name:sha(p) for p in paths}
record=dict(container=container['Id'],image=container['Image'],inputs=inputs)
(root/f'{case}-recovery-inputs.json').write_text(json.dumps(record,indent=2))
while not (work/'startup.json').exists():
    if 'subprocess.TimeoutExpired' in log.read_text():
        if not running():break
    time.sleep(45)
else:sys.exit(0)
assert not (work/'startup.json').exists()
assert inputs=={p.name:sha(p) for p in paths}
assert 'Simulation executed from .control section' in (work/'tb.cir.log').read_text()
data=np.loadtxt(work/'tran.txt')
t=data[:,0]
assert data.shape[1]==12 and np.isfinite(data).all() and abs(t[-1]-45e-9)<1e-13 and np.all(np.diff(t)>0)
record.update(model=case.split('-')[0],view='rc',collector=sha(Path(__file__)),cli_timeout=True)
for name,col,threshold in [('ph0',9,1.475),('ckp0',11,1.65)]:
    y=data[:,col]
    up=t[1:][(y[:-1]<=threshold)&(y[1:]>threshold)]
    good=up[up>10e-9]
    record[name]=dict(edges_ns=(up*1e9).tolist(),swing_V=float(np.ptp(y[t>20e-9])),frequency_MHz=1e-6/np.mean(np.diff(good)) if len(good)>3 else None)
tmp=work/'recovered.tmp'
tmp.write_text(json.dumps(record,indent=2))
tmp.rename(work/'startup.json')
