"""Independent 40-bit word clock and far-end PRBS7 measurement from nominal TX traces."""
import hashlib, json, sys
from pathlib import Path
import numpy as np

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def rising(t,y):
    ix=np.flatnonzero((y[:-1]<=1.65)&(y[1:]>1.65))
    return t[ix]+(t[ix+1]-t[ix])*(1.65-y[ix])/(y[ix+1]-y[ix])

def patterns(n):
    seq=[1]*7
    for i in range(120):seq.append(seq[i]^seq[i+1])
    rotations=np.array([np.resize(np.roll(seq,k),n) for k in range(127)],dtype=bool)
    return np.concatenate([rotations,~rotations])

def phase(data):
    t=data[:,0]
    assert data.shape[1]==4 and np.isfinite(data).all() and t[0]==0 and (np.diff(t)>0).all()
    assert abs(t[-1]-144.043e-9)<1e-13
    e=rising(t,data[:,2])
    e=e[e>2e-9]
    assert len(e)>=4
    return 40/np.median(np.diff(e[1:]))

def score(data,rate):
    t=data[:,0]
    assert data.shape[1]==30 and np.isfinite(data).all() and t[0]==0 and (np.diff(t)>0).all()
    assert abs(t[-1]-301.965e-9)<1.1e-11
    run=rising(t,data[:,9])[0]
    words=rising(t,data[:,2])
    edges=words[words>run+80/rate][2:-1]
    count=(len(edges)-1)*40
    assert count>=200
    base=np.interp(np.arange(count)/40,np.arange(len(edges)),edges)
    ui=(edges[-1]-edges[0])/count
    v=data[:,7]-data[:,8]
    v-=np.percentile(v[(t>edges[0])&(t<edges[-1])],[1,99]).mean()
    refs=patterns(count)
    def sample(index):return np.interp(base+index*ui/64,t,v)
    def best(index):
        y=sample(index)
        errors=np.count_nonzero(refs!=(y>0),axis=1)
        return int(errors.min()),-abs(y).min(),index,int(errors.argmin())
    errors,_,center,rotation=min(best(i) for i in range(0,64,2))
    expected=refs[rotation]
    low=high=center
    if errors==0:
        while low>center-64 and np.array_equal(sample(low-1)>0,expected): low-=1
        while high<center+64 and np.array_equal(sample(high+1)>0,expected): high+=1
        mid=sample((low+high)/2)
        height=mid[expected].min()-mid[~expected].max()
        corrupted=mid>0
        corrupted[count//2]^=True
        assert np.count_nonzero(refs!=corrupted,axis=1).min()==1
    else:height=0.
    assert np.count_nonzero(refs,axis=1).min()>0
    return dict(bits=count,errors=errors,rate_gbps=round(1e-9/ui,4),ui_ps=round(ui*1e12,2),
                eye_h_v=round(float(height),4),eye_w_ui=round((high-low)/64,3),
                eye_w_ps=round((high-low)*ui*1e12/64,1))

if __name__=='__main__':
    root=Path(sys.argv[1])
    record=json.loads((root/'v9tt.json').read_text())
    assert record['vdd']==3.3 and record['n_over']==1
    with np.load(root/'traces.npz') as traces:
        rate=phase(traces['phase'])
        assert abs(rate-record['stim_rate'])<1
        result=score(traces['data'],rate)
    for k,v in result.items():assert v==record['far'][k],(k,v,record['far'][k])
    ok=result['errors']==0 and result['bits']>=200 and result['eye_h_v']>=.2 and result['eye_w_ui']>=.45
    assert ok==record['ok']
    print(json.dumps(dict(phase_rate_Hz=rate,far=result,eye_pass=ok,trace=digest(root/'traces.npz')),indent=2))
