"""Track the original simulator through CLI timeout and validate the full routed enable waveform."""
import hashlib,sys,json,subprocess,time
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parent
case=sys.argv[1]
assert case in ('min','max')
work=root/'enable'/case
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
ids=subprocess.check_output(['docker','ps','-q'],text=True).split()
c,=[c for c in json.loads(subprocess.check_output(['docker','inspect',*ids])) if any(m['Source']==str(work) for m in c['Mounts'])]
m=json.loads((work/'inputs.json').read_text())
base=root/'startup/new-rc/startup.json'
ref=json.loads(base.read_text())
assert c['Image']==ref['image'] and sha(base)==m['base']
for p in work.glob('*.spice'):assert sha(p)==ref['inputs'][p.name]
spef=root.parents[1]/f'killers/k4/wired/bootpath/spef/top_{case}.spef'
pnl=Path('/tmp/v9b-publish-main/projects/programmable_transceiver_platform/integration/macro/wired/pt_digital_macro.pnl.v')
assert sha(pnl)==m['pnl'] and sha(spef)==m['spef'] and sha(work/'tb.cir')==m['deck']
paths=[work/'inputs.json',work/'tb.cir',*work.glob('*.spice'),base,spef,pnl,root/'routed_enable.py',Path(__file__)]
def inputs():return {str(p):sha(p) for p in paths}
rec=dict(container=c['Id'],image=c['Image'],files=inputs())
(work/'verified-inputs.json').write_text(json.dumps(rec,indent=2))
rc=subprocess.check_output(['docker','wait',c['Id']],text=True).strip()
assert rc=='0' and inputs()==rec['files']
for _ in range(60):
    if (work/'result.json').exists() or 'subprocess.TimeoutExpired' in (root/f'enable-{case}.log').read_text():break
    time.sleep(2)
assert 'Simulation executed from .control section' in (work/'tb.cir.log').read_text()
data=np.loadtxt(work/'tran.txt')
t=data[:,0]
assert data.shape[1]==15 and np.isfinite(data).all() and np.all(np.diff(t)>0)
assert abs(t[-1]-45e-9)<1e-13 and np.diff(t).max()<4.01e-12
m['wave']=sha(work/'tran.txt')
for key,col in zip(['ph0','ckp0','source','enable','bias_enable'],[9,11,12,13,14]):
    y=data[:,col]
    h=1.475 if col==9 else 1.65
    rises=np.flatnonzero((y[:-1]<=h)&(y[1:]>h))+1
    m[key]=dict(edges_ns=(t[rises]*1e9).tolist(),swing_V=float(np.ptp(y[t>20e-9])),final_V=float(y[-1]))
if (work/'result.json').exists():assert m==json.loads((work/'result.json').read_text())
else:
    assert 'subprocess.TimeoutExpired' in (root/f'enable-{case}.log').read_text()
    m['cli_timeout']=True
(work/'verified.json').write_text(json.dumps(m,indent=2))
print(m)
