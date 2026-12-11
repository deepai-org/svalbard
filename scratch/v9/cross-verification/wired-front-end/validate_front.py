"""Reject partial transients and distinguish recurrence checks from full-pattern errors."""
from pathlib import Path
import sys, json, hashlib
import numpy as np
from check_eye import check

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def validate(src):
    report,=(src/'runs').glob('*/result.json')
    sl,=(src/'runs').glob('sl_*.npz')
    raw=report.parent/'fe.txt'
    r=json.loads(report.read_text())
    d=np.loadtxt(raw)
    t=d[:,0]
    if abs(t[-1]*1e9-r['T_ns'])>.01:
        raise ValueError(f"partial capture {t[-1]*1e9:.6f} of {r['T_ns']:.6f} ns")
    assert d.shape[1]==7 and np.isfinite(d).all() and np.all(np.diff(t)>0)
    assert t[0]<8.1e-12 and np.diff(t).max()<8.1e-12
    assert not r.get('error')
    for p,h in json.loads((src/'inputs.json').read_text())['inputs'].items():assert sha(p)==h
    for p,h in r['sha256'].items():assert 'sha256:'+sha(report.parent/p)==h
    with np.load(sl) as f:
        ui=float(f['ui'])
        grid=(381*1.2+np.arange(381*64)/64)*ui
        assert grid[-1]<t[-1]
        for key,col in [('p',5),('n',6)]:
            np.testing.assert_allclose(np.interp(grid,t,d[:,col]),f[key],atol=1e-10,rtol=0)
        v=(f['p']-f['n']).reshape(381,64)
    x=np.tile(v>0,(2,1))
    violations=np.count_nonzero(x[7:]^(x[:-7]^x[1:-6]),axis=0)
    assert violations.min()==r['sl_ideal_errors_best']
    assert np.count_nonzero(violations==0)==round(64*r['sl_open_phases_ui'])
    result=check(src/'runs')
    result.update(transient_samples=len(t),end_ns=t[-1]*1e9,recurrence_errors=int(violations.min()),
        all_zero_phases=np.where(~np.any(x,axis=0))[0].tolist(),replay_ui_ps=ui*1e12,
        source_ui_ps=r['prep']['tx_ui_ps'],raw_sha256=sha(raw))
    return result
if __name__=='__main__':
    print(json.dumps(validate(Path(sys.argv[1])),indent=2))
