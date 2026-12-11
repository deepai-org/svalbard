"""Recompute rising crossings on identical CDR drive conditions for the ring models."""
import hashlib,json,re
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parent

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def normalized(p):
    lines=p.read_text().splitlines()
    return [l for l in lines if not l.startswith(('.include ','.ic ','tran ','* '))]

base=root/'calibration/runs/C6_tt_2g4'
out={}
for version in ('new','old'):
    for view in ('hier','conly','rc'):
        name=version+'-'+view
        f=base if name=='new-hier' else root/'startup'/name
        if not (f/'tran.txt').exists() or (f!=base and not (f/'startup.json').exists()): continue
        deck=f/'tb.cir'
        assert normalized(deck)==normalized(base/'tb.cir')
        for dep in ['cdr.rcfix.spice','ptrim.ext.spice','slicer.ext.spice']:
            assert digest(f/dep)==digest(base/dep)
        includes=re.findall(r'^\.include (\S+)',deck.read_text(),re.M)
        model=f/includes[1]
        ic,=re.findall(r'^\.ic (.*)',deck.read_text(),re.M)
        assert set(re.findall(r'=([0-9.]+)',ic))=={'1.1427'}
        d=np.loadtxt(f/'tran.txt')
        assert d.shape[1]==12 and np.isfinite(d).all() and (np.diff(d[:,0])>0).all()
        assert abs(d[-1,0]-(300 if f==base else 45)*1e-9)<1e-13
        row=dict(deck=digest(deck),model=digest(model),wave=digest(f/'tran.txt'),endpoint_ns=d[-1,0]*1e9)
        t=d[:,0]
        for key,j,threshold in [('PH0',9,1.475),('CKP0',11,1.65)]:
            y=d[:,j]
            edges=t[1:][(y[1:]>threshold)&(y[:-1]<=threshold)]
            stable=edges[(edges>=20e-9)&(edges<45e-9)]
            row[key]=dict(edges_20_45ns=len(stable),last_edge_ns=edges[-1]*1e9 if len(edges) else None,
                          swing_V=np.ptp(y[(t>=20e-9)&(t<45e-9)]),
                          frequency_MHz=1e-6/np.mean(np.diff(stable)) if len(stable)>3 else None)
        out[name]=row
print(json.dumps(out,indent=2))
