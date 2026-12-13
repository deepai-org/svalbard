"""Compare switched RX ring bias and charge pump voltage against PH0 onset."""
from pathlib import Path
import hashlib,io,gzip,json,sys
import numpy as np
from nodes import here,startup
if not __debug__:raise RuntimeError('assertions required')
def measure(c):
    d=startup/'evidence'/('board-sparse-'+c)
    meta=json.loads((d/'inputs.json').read_text())
    data=gzip.decompress((d/'tran.txt.gz').read_bytes())
    digest=hashlib.sha256(data).hexdigest()
    assert digest==json.loads((d/'metrics.json').read_text())['trace_sha256']
    assert meta['feedback'] is False and meta['corner']==c
    a=np.loadtxt(io.BytesIO(data))
    t=a[:,0]*1e9-meta['enable_ns']
    assert np.isfinite(a).all() and np.all(np.diff(t)>0)
    x=dict(zip(meta['columns'],a[:,1:].T,strict=True))
    assert abs(t[-1]-320)<.0001
    cap=meta['nets']['BIAS_pll_ring_rx']['cap_pF']
    ts=[-1,0,5,10,20,55,100,150,200,225,250,275,300,320]
    vals={key:np.interp(ts,t,x[key]).tolist() for key in ['core_bias.TRK_PLL','core_bias.EN_pll_ring_rx','pll_cdr.IBIAS','pll_cdr.ATB_VCTRL','rx']}
    ib=vals['pll_cdr.IBIAS']
    def first(y):
        i, *_ = np.flatnonzero((t[:-1]>=0)&(y[:-1]<0)&(y[1:]>=0))
        return float(t[i]-y[i]*(t[i+1]-t[i])/(y[i+1]-y[i]))
    return dict(sha256=digest,ns=ts,volts=vals,route_pF=cap,route_only_uA_scale=1000*cap*(ib[5]-ib[4])/35,
        enable_90_ns=first(x['core_bias.EN_pll_ring_rx']-.9*x['vdd']),
        ibias_90_of_150ns_value_ns=first(x['pll_cdr.IBIAS']-.9*ib[7]),
        ph0_half_rail_ns=first(x['pll_cdr.PH0']-.5*x['rx']))
if __name__=='__main__':
    result={c:measure(c) for c in ('tt','ss','ff')}
    f=here/'evidence/bias-start.json'
    if sys.argv[1:]==['--record']:f.write_text(json.dumps(result,indent=2)+'\n')
    else:assert result==json.loads(f.read_text())
    for c,r in result.items():print(c,*[round(r[k],3) for k in ['enable_90_ns','ibias_90_of_150ns_value_ns','ph0_half_rail_ns','route_only_uA_scale']])
