"""Repeat CTLE-off using the original initialized deck with the SPARSE solver."""
from pathlib import Path
import shutil,hashlib,json,sys
import numpy as np
sys.path.insert(0,'/home/ubuntu/svalbard-coord/scratch/v6/firstlight-wired')
import fl6
import route_fe
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
case='FE_ctleoff_tt'
base=Path('max-'+case)
ref=base/'runs'/case
record=json.loads((base/'inputs.json').read_text())
for p,h in record['inputs'].items():assert sha(p)==h
log=(ref/'tb.cir.log').read_text()
assert 'tran simulation(s) aborted' in log and 'd.xctle.d5' in log
last=np.loadtxt(ref/'fe.txt')[-1,0]
assert last<37e-9
r=dict(last_s=last,reason='d.xctle.d5 timestep too small',hashes={p:sha(ref/p) for p in ('fe.txt','tb.cir','tb.cir.log','result.json')})
Path('aborted-off.json').write_text(json.dumps(r,indent=2))
original=fl6.f.ngspice
def run(work,deck,**kwargs):
    assert sha(work/deck)==sha(ref/deck)
    if deck=='op.cir':
        shutil.copyfile(ref/'op.txt',work/'op.txt')
        return
    assert deck=='tb.cir'
    for p in ref.glob('*.spice'):assert sha(p)==sha(work/p.name)
    path=work/deck
    s=path.read_text()
    assert s.count('.options klu')==1
    path.write_text(s.replace('.options klu','.options sparse'))
    files=[path,Path(__file__),ref/'tb.cir',ref/'op.txt',*work.glob('*.spice')]
    hashes={str(p):sha(p) for p in files}
    (work/'retry.json').write_text(json.dumps(hashes,indent=2))
    result=original(work,deck,**kwargs)
    assert all(sha(p)==h for p,h in hashes.items())
    assert 'Using SPARSE 1.3' in result and 'aborted' not in result
    wave=np.loadtxt(work/'fe.txt')
    assert abs(wave[-1,0]-349.145e-9)<1e-13 and np.diff(wave[:,0]).max()<8.01e-12
    return result
fl6.f.ngspice=run
route_fe.main(Path(fl6.__file__).parent,Path('../../killers/k4/wired/bootpath/spef/top_max.spef').resolve(),Path('sparse-off').resolve(),case)
