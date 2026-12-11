"""Retry after savecurrents=0 triggered global device-current storage in ngspice 47."""
import hashlib, json, runpy, shutil, sys
from pathlib import Path
import numpy as np
here=Path(__file__).resolve().parent
failed=here/'failed-current-save/tx-max'
def sha(p):
    with Path(p).open('rb') as fd:return hashlib.file_digest(fd,'sha256').hexdigest()
record=json.loads((failed/'inputs.json').read_text())
for path,h in record['inputs'].items():assert sha(path)==h, path
sys.path.insert(0,'/home/ubuntu/svalbard-coord/scratch/wired_tx/s16')
import chain16
original=chain16.tools.ngspice_host
def retry(work,deck,**kwargs):
    work=Path(work)
    old=failed/'runs/v9tt'/work.name
    for p in [work/deck,*work.glob('*.spice')]:
        assert sha(p)==sha(old/p.name),p
    if work.name=='phase':
        data=np.loadtxt(old/'wave.txt')
        assert np.isfinite(data).all() and (np.diff(data[:,0])>0).all() and abs(data[-1,0]-1.44043e-7)<1e-13
        shutil.copyfile(old/'wave.txt',work/'wave.txt')
        return
    assert work.name=='data'
    path=work/deck
    text=path.read_text()
    opt='.option savecurrents=0\n'
    assert text.count(opt)==1 and text.count('Rtxroute')==66
    path.write_text(text.replace(opt,''))
    (work/'retry.json').write_text(json.dumps(dict(old=sha(old/deck),new=sha(path),phase=sha(old.parent/'phase/wave.txt'),
        retry=sha(__file__),removed=opt),indent=2))
    original(work,deck,**kwargs)
    data=np.loadtxt(work/'wave.txt')
    stop=float(next(l.split()[2] for l in text.splitlines() if l.startswith('.tran ')))
    assert data.shape[1]==30 and np.isfinite(data).all() and (np.diff(data[:,0])>0).all() and abs(data[-1,0]-stop)<1.1e-11
chain16.tools.ngspice_host=retry
state=runpy.run_path(str(here/'run_tx.py'))
assert state['result'].get('far') and state['result']['far']['ui_ps']>0
