"""Compare each phase to a full nonzero maximal sequence, including wrap-around."""
from pathlib import Path
import sys,json,hashlib
import numpy as np
def check(folder):
    sl,=folder.glob('sl_*.npz')
    result,=folder.glob('*/result.json')
    report=json.loads(result.read_text())
    with np.load(sl) as f:
        v=(f['p']-f['n']).reshape(381,64)
        assert np.isfinite(v).all() and abs(f['ui']*1e12-report['ui_ps'])<1e-6
    seed=[1]*7
    for i in range(120):seed.append(seed[i]^seed[i+1])
    patterns=np.array([np.tile(np.roll(seed,i),3) for i in range(127)],dtype=bool)
    assert np.unique(patterns,axis=0).shape[0]==127
    def score(sign):
        return np.count_nonzero(patterns[:,:,None]!=sign[None,:,:],axis=1)
    assert score(np.zeros_like(v,dtype=bool)).min()==192
    errors=score(v>0)
    opt=errors.min(axis=0)
    valid=np.where(opt==0)[0]
    record=dict(exact_phases=valid.tolist(),min_bit_errors=int(opt.min()),symbols=381,
        sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [sl,result]})
    if len(valid):
        assert len(valid)==round(64*report['sl_open_phases_ui'])
        margin=2e3*np.min(np.abs(v),axis=0)
        idx=int(valid[np.argmax(margin[valid])])
        assert abs(margin[idx]-report['sl_eye_h_mVppd_best'])<1e-6
        changed=v>0
        changed[0,idx]=~changed[0,idx]
        assert score(changed)[...,idx].min()==1
        record.update(best_phase=idx,rotation=int(errors[:,idx].argmin()),margin_mVppd=margin[idx])
    return record
if __name__=='__main__':print(json.dumps(check(Path(sys.argv[1])),indent=2))
