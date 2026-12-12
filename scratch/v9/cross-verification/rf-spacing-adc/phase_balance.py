"""Measure differential LO fundamentals over the 240-cycle mixer window."""
from pathlib import Path
import gzip
import hashlib
import io
import json
import sys
import numpy as np

if not __debug__:
    raise RuntimeError('Assertions required')

def analyze(t,pins):
    frequency=2.4e9
    assert t[0]<=80e-9 and t[-1]>=180e-9-1e-15
    assert np.all(np.diff(t)>0) and np.diff(t).max()<1/(40*frequency)
    # Interpolate onto an integer number of periods to avoid weighting
    # dense integration samples more heavily than sparse ones.
    n=256
    index=np.arange(n*240)
    times=80e-9+index/(frequency*n)
    basis=np.exp(-2j*np.pi*index/n)
    vectors={}
    result={}
    for channel in 'iq':
        p,m=(np.interp(times,t,pins[channel+k]) for k in 'pn')
        assert np.all(np.isfinite(p+m))
        d=p-m
        vectors[channel]=2*np.mean(d*basis)
        result[channel]=dict(fundamental_Vpp=float(2*abs(vectors[channel])),
                             common_mode_V=float(np.mean((p+m)/2)),
                             mean_cycle_Vpp=float(np.mean(np.ptp(d.reshape(240,n),axis=1))))
    ratio=vectors['q']/vectors['i']
    result['Q_over_I_dB']=float(20*np.log10(abs(ratio)))
    result['Q_minus_I_deg']=float(np.angle(ratio,deg=True))
    result['error_from_Q_lag_90_deg']=(result['Q_minus_I_deg']+270)%360-180
    return {k:({key:round(y,7) for key,y in x.items()} if isinstance(x,dict) else round(x,7)) for k,x in result.items()}

def measure(path):
    raw=path.read_bytes()
    if path.suffix=='.gz':
        raw=gzip.decompress(raw)
    f=io.BytesIO(raw)
    cols=f.readline().decode().lower().split()
    data=np.loadtxt(f)
    assert cols[0]=='time' and len(set(cols))==len(cols)==data.shape[1]==13
    pins={k:data[:,cols.index('v(l'+k+')')] for k in ('ip','in','qp','qn')}
    return dict(wave_sha256=hashlib.sha256(raw).hexdigest(),**analyze(data[:,0],pins))

def controls():
    t=np.arange(0,180001)*1e-12
    a=2*np.pi*2.4e9*t
    for phase,expected in [(-90,0),(-80,10),(90,-180)]:
        p=np.sin(a)
        q=.5*np.sin(a+np.deg2rad(phase))
        metrics=analyze(t,dict(ip=2+p,**{'in':2-p},qp=2+q,qn=2-q))
        assert abs(metrics['i']['fundamental_Vpp']-4)<.0001
        assert abs(metrics['q']['fundamental_Vpp']-2)<.0001
        assert abs(metrics['Q_over_I_dB']+6.0206)<.0001
        assert abs((metrics['error_from_Q_lag_90_deg']-expected+180)%360-180)<.0001

if __name__=='__main__':
    controls()
    for name in sys.argv[1:]:
        print(json.dumps(measure(Path(name)),indent=2))
