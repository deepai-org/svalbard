"""Reconstruct the original edge-counting preparation up to its clean-segment gate."""
from pathlib import Path
import json,sys
import numpy as np
src=Path(sys.argv[1])
with np.load(src/'traces.npz') as f:d=f['data']
ui=json.loads((src/'v9tt.json').read_text())['far']['ui_ps']*1e-12
t=d[:,0]
v=d[:,7]-d[:,8]
keep=t>t[np.argmax(d[:,9]>1.65)]+25e-9
v-=v[keep].mean()
i=np.flatnonzero((np.diff(np.sign(v))!=0)&keep[:-1])
tc=t[i]-v[i]*np.diff(t)[i]/np.diff(v)[i]
gaps=np.rint(np.diff(tc)/ui).astype(int)
n=np.r_[0,np.cumsum(gaps)]
slope,offset=np.linalg.lstsq(np.c_[n,np.ones(len(n))],tc,rcond=None)[0]
trend=slope*n+offset
slow=trend+np.convolve(np.pad(tc-trend,15,mode='edge'),np.ones(31)/31,mode='valid')
centres=np.interp(np.arange(n[-1]-1)+.5,n,slow)
bits=np.interp(centres,t,v)>0
def bad(b):return np.flatnonzero(b[7:]!=(b[:-7]^b[1:-6]))+7
if len(bad(bits))>len(bits)/4:bits=~bits
errors=bad(bits)
stop=min(len(bits)-2,int(errors[0])-8) if len(errors) else len(bits)-2
result=dict(crossings=len(tc),rounded_zero_intervals=int((gaps==0).sum()),decoded=len(bits),errors=len(errors),
            first_errors=errors[:12].tolist(),eligible_stop=stop,required=381,start=stop-381)
print(json.dumps(result,indent=2))
