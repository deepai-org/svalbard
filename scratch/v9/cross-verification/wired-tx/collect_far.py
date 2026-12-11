from pathlib import Path
import json,shutil
import numpy as np
from check_far import digest,phase,score
from txroutes import build
root=Path('tx-max')
work=root/'runs/v9tt'
out=Path('/tmp/v9b-publish-main/scratch/v9/cross-verification/wired-tx/nominal')
out.mkdir(exist_ok=True)
inputs=json.loads((root/'inputs.json').read_text())
for name,h in inputs['inputs'].items():assert digest(Path(name))==h
sp,=[Path(s) for s in inputs['inputs'] if s.endswith('top_max.spef')]
lines,totals=build(sp)
assert totals==inputs['routes']
deck=work/'data/tb.sp'
data=deck.read_text().splitlines()
assert lines==[s for s in data if s.startswith(('Rtxroute','Ctxroute'))]
pad,=[s.split() for s in data if s.startswith('XPAD ')]
for name in totals:assert pad.count('remote_'+name)==1 and name not in pad
assert (work/'data/retry.json').read_bytes()==(out.parent/'data-retry.json').read_bytes()
retry=json.loads((work/'data/retry.json').read_text())
assert retry['new']==digest(deck) and retry['phase']==digest(work/'phase/wave.txt')
paths={p:work/p/'wave.txt' for p in ['phase','data']}
traces={k:np.loadtxt(p) for k,p in paths.items()}
rate=phase(traces['phase'])
print(score(traces['data'],rate))
report=root/'results/v9tt.json'
shutil.copyfile(report,out/report.name)
np.savez_compressed(out/'traces.npz',**traces)
for k,trace in traces.items():assert np.array_equal(trace,np.load(out/'traces.npz')[k])
(out/'binding.json').write_text(json.dumps({str(p):digest(p) for p in [report,deck,work/'phase/tb.sp',root/'inputs.json',*paths.values(),out/'traces.npz']},indent=2))
