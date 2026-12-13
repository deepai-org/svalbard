"""Measure TX source, divider and each converter clock pin separately."""
import gzip,hashlib,io,json,sys,tempfile
from pathlib import Path
import numpy as np
from tx_clock import build,here
from observe_check import edges
if not __debug__:raise RuntimeError('assertions required')
def analyze(a,m):
    assert np.isfinite(a).all()
    t=a[:,0]*1e9-m['enable_ns']
    start=m.get('start_ns',0)
    end=m.get('stop_ns',325)
    assert np.all(np.diff(t)>0) and abs(t[-1]-end)<.0001
    if start:assert start-.02<t[0]<start+.02
    else:assert t[0]<-1e6
    x=dict(zip(m['columns'],a[:,1:].T,strict=True))
    on=t>=40
    assert on.any()
    for key in ('en','ws','cs','pll_tx.EN'):
        assert min(x[key][on])>2.97,key
        if not start:assert max(x[key][t<-1])<.33,key
    names=['pll_tx.REF','pll_tx.PH0','pll_tx.PH1','pll_tx.FBCK','clockmux.WIRE',
           'prescale_conv.CK_OUT','clockmux.CONV_CLK','adc_i.CLK','adc_q.CLK']
    series={}
    stages={}
    for n in names:
        v=x[n]
        level=x['tx']/2 if n in ('pll_tx.PH0','pll_tx.PH1','pll_tx.FBCK') else 1.65
        r=edges(t,v-level,0)
        r=r[r>=0]
        series[n]=r
        recent=r[r>=125]
        stages[n]=dict(rises_ns=np.round(r,6).tolist(),min_V=float(v[on].min()),max_V=float(v[on].max()),
            late_MHz=float(1000*(len(recent)-1)/(recent[-1]-recent[0])) if len(recent)>1 else None,
            late_periods_ns=np.round(np.diff(recent),6).tolist())
    gaps={}
    for n,ref in [('pll_tx.FBCK','pll_tx.PH0'),('prescale_conv.CK_OUT','clockmux.WIRE')]:
        r=series[n];gaps[n]=np.diff(series[ref].searchsorted(r[r>=40])).tolist()
    steps=np.diff(t)[t[1:]>=0]*1000
    return dict(div=m['div'],stages=stages,division_counts=gaps,peak_step_ps=float(max(steps)),
        steps_above_4p1ps=int(sum(steps>4.1)),
        **{f'voltages_{max(start,40)}_{end}_ns':{k:[float(x[k][on].min()),float(x[k][on].max())] for k in ['tx','pll_tx.LOCK','pll_tx.IBIAS','pll_tx.ATB_VCTRL']}})
def check(d,archive):
    info=json.loads((d/'inputs.json').read_text())
    div=info['div']
    with tempfile.TemporaryDirectory() as tmp:
        fresh=Path(tmp)/'check'
        if 'start_ns' in info:
            from tx_long import build as extend
            extend(fresh)
        else:build(fresh,here/f'evidence/tx-select/tx{div}.json',div)
        for p in fresh.iterdir():
            if archive or p.name in ('tb.cir','inputs.json'):
                assert p.read_bytes()==(d/p.name).read_bytes(),p
    if archive:
        assert (d/'sim.exit').read_text().strip()=='0'
        log=(d/'tb.cir.log').read_text()
        assert 'ngspice-46 done' in log and 'aborted' not in log and 'Error:' not in log
        data=(d/'tran.txt').read_bytes()
    else:data=gzip.decompress((d/'tran.txt.gz').read_bytes())
    result=analyze(np.loadtxt(io.BytesIO(data)),info)
    result['trace_sha256']=hashlib.sha256(data).hexdigest()
    if archive:
        dest=here/'evidence'/('long16' if 'start_ns' in info else f'txplay{div}')
        dest.mkdir(exist_ok=True)
        for name in ('inputs.json','tb.cir'):(dest/name).write_bytes((d/name).read_bytes())
        (dest/'tran.txt.gz').write_bytes(gzip.compress(data,compresslevel=3,mtime=0))
        (dest/'metrics.json').write_text(json.dumps(result,indent=2)+'\n')
    else:assert result==json.loads((d/'metrics.json').read_text())
    print(result['division_counts'])
    for name,item in result['stages'].items():print(name,len(item['rises_ns']),item['rises_ns'][:2],item['late_MHz'])
if __name__=='__main__':check(Path(sys.argv[-1]),'--archive' in sys.argv)
