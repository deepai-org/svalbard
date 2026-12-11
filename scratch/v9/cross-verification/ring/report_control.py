"""Compare the old and new CDR ring models using the same 45 ns wired bench."""
from pathlib import Path
import hashlib, json, sys
import numpy as np
root=Path(__file__).resolve().parent/'startup'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def check(case):
    work=root/case
    report=json.loads((work/'startup.json').read_text())
    ring='pll_ring.rc.spice' if case=='signed-rc' else 'pt_pll_ring.rc.spice'
    for f,h in report['inputs'].items():
        assert sha((root.parent if f.endswith('.py') else work)/f)==h
    deck=(work/'tb.cir').read_text().replace('.include '+ring,'.include pt_pll_ring.rc.spice')
    assert deck==(root/'new-rc/tb.cir').read_text()
    for dep in ['cdr.rcfix.spice','ptrim.ext.spice','slicer.ext.spice']:
        assert sha(work/dep)==sha(root/'new-rc'/dep)
    assert report['image']==json.loads((root/'new-rc/startup.json').read_text())['image']
    data=np.loadtxt(work/'tran.txt')
    t=data[:,0]
    assert data.shape[1]==12 and np.isfinite(data).all() and (np.diff(t)>0).all() and abs(t[-1]-45e-9)<1e-13
    record=dict(wave=sha(work/'tran.txt'),model=sha(work/ring),deck=sha(work/'tb.cir'))
    for col,key,threshold in [(9,'ph0',1.475),(11,'ckp0',1.65)]:
        y=data[:,col]
        up=t[1:][(y[1:]>threshold)&(y[:-1]<=threshold)]
        assert np.allclose(up*1e9,report[key]['edges_ns'],atol=1e-8,rtol=0)
        mask=(t>=20e-9)&(t<45e-9)
        edges=up[(up>=20e-9)&(up<45e-9)]
        record[key]=dict(rises=len(edges),swing_mV=1000*np.ptp(y[mask]),last_ns=up[-1]*1e9 if len(up) else None)
    return record


if __name__=='__main__':
    case=sys.argv[1]
    assert case in ('old-rc','signed-rc')
    rows={k:check(k) for k in ('new-rc',case)}
    assert rows['new-rc']['model'].startswith('788b33e8')
    assert rows[case]['model'].startswith('3c54f696' if case=='old-rc' else '54eaa5c8')
    (root/(case+'-comparison.json')).write_text(json.dumps(rows,indent=2))
    for k,row in rows.items():
        print(f"{k} {row['model'][:8]} PH0/CKP0 rises {row['ph0']['rises']}/{row['ckp0']['rises']}, swings {row['ph0']['swing_mV']:.3f}/{row['ckp0']['swing_mV']:.3f} mV.",end=' ')
