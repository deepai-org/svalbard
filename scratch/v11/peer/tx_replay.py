"""Check wired v9 spacing, duty and archived far-end eyes for the frozen layout."""
from pathlib import Path
import gzip,hashlib,io,json,subprocess,sys
import numpy as np
if not __debug__:raise RuntimeError('assertions required')
here=Path(__file__).resolve().parent
prior=here.parents[1]/'v9'
tx=prior/'cross-verification/wired-tx'
ref=json.loads((prior/'wired-cross-verification/tim13/v9.json').read_text())
wave=gzip.decompress((here/'ring_tt.txt.gz').read_bytes())
assert hashlib.sha256(wave).hexdigest()==ref['sha256']['wave_q_pll_ring_core.v9.txt']
a=np.loadtxt(io.BytesIO(wave))
assert a.shape[1]==9 and np.isfinite(a).all() and np.all(np.diff(a[:,0])>0)
t=a[:,0]*1e12
def rise(y):
    i=np.flatnonzero((y[:-1]<0)&(y[1:]>=0))
    return t[i]-y[i]*np.diff(t)[i]/np.diff(y)[i]
r=[]
duty=[]
for v in a[:,1:].T:
    up=rise(v-1.475)
    down=rise(1.475-v)
    up=up[up>=10000]
    r.append(up)
    pulses=[]
    for start,end in zip(up,up[1:]):
        mid,=down[(down>start)&(down<end)]
        pulses.append((mid-start)/(end-start))
    assert len(pulses)>=8
    duty.extend(pulses)
spacing=[]
for start,end in zip(r[0],r[0][1:]):
    edges=[]
    for k,ch in enumerate(r):
        edge,=ch[(ch>=start)&(ch<end)]
        edges.append((edge,k))
    times,order=zip(*sorted(edges))
    assert list(order)==ref['phase_order']
    spacing.append(np.diff([*times,end]))
assert len(spacing)==ref['cycles']
med=np.median(spacing,axis=0)
assert np.allclose(med,ref['median_spacings_ps'],atol=1e-7,rtol=0)
worst=max(abs(med-np.median(np.diff(r[0]))/8))
assert abs(worst-ref['worst_spacing_deviation_ps'])<1e-7
print('TT spacing error ps',worst,'duty range across',len(duty),'cycles',min(duty),max(duty))
for case in ('nominal','min','width'):
    result=subprocess.check_output([sys.executable,'-B',tx/'check_far.py',tx/case],cwd=tx)
    ref=json.loads((tx/case/('check.json' if case=='nominal' else 'check_far.json')).read_text())
    assert json.loads(result)==ref
    print(case,ref['far'],ref['eye_pass'])
