"""Connected buffered-LO R5 diagnostic using both ADC pin waveforms when available."""
import gzip,hashlib,io,json,sys
from pathlib import Path
import numpy as np
from rx_chain import build as chain,here
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def simplify(t,y,tol=.0002):
    """Remove PWL points only where linear interpolation preserves voltage."""
    keep={0,len(t)-1}
    todo=[(0,len(t)-1)]
    while todo:
        lo,hi=todo.pop()
        if hi<=lo+1:continue
        v=y[lo]+(y[hi]-y[lo])*(t[lo:hi+1]-t[lo])/(t[hi]-t[lo])
        err=abs(y[lo:hi+1]-v)
        j=int(err.argmax())
        if err[j]>tol:
            mid=lo+j
            assert lo<mid<hi
            keep.add(mid);todo.extend([(lo,mid),(mid,hi)])
    idx=sorted(keep)
    assert max(abs(y-np.interp(t,t[idx],y[idx])))<=tol
    return idx
def playback(clock):
    path=here/'evidence'/clock
    m=json.loads((path/'inputs.json').read_text())
    data=gzip.decompress((path/'tran.txt.gz').read_bytes())
    digest=hashlib.sha256(data).hexdigest()
    assert digest==json.loads((path/'metrics.json').read_text())['trace_sha256']
    assert m['div']==(16 if clock=='long16' else int(clock[6:]))
    a=np.loadtxt(io.BytesIO(data),usecols=[0]+[1+m['columns'].index('adc_'+ch+'.CLK') for ch in 'iq'])
    t=a[:,0]*1e9-m['enable_ns']+(-425 if clock=='long16' else 75)
    assert np.isfinite(a).all() and np.all(np.diff(t)>0) and t[0]<0 and abs(t[-1]-400)<.0001
    u=np.r_[0.,t[(t>0)&(t<399.9999)],400.]
    text=''
    for ch,v in zip('iq',a[:,1:].T,strict=True):
        y=np.interp(u,t,v)
        idx=simplify(u,y)
        text+=f'Vclk{ch} clk_{ch} VSS PWL(\n'+''.join(f'+ {u[j]:.9f}n {y[j]:.12g}\n' for j in idx)+'+ )\n'
    return text,digest
def build(dest,stim,clock):
    assert clock in ('txplay16','txplay4','ideal','long16')
    chain(dest,stim,'screen')
    m=json.loads((dest/'inputs.json').read_text())
    deck=dest/'tb.cir'
    ctl=dest/'adc-control.spice'
    inst=dest/'filter-adc-instances.spice'
    text=deck.read_text()
    assert text.count('tran 8p 895n 0n 8p')==1
    text=text.replace('tran 8p 895n 0n 8p','tran 8p 400n 0n 8p')
    if clock!='ideal':
        # The v10 RX circuit used host_follow. Every sampled non-clock field
        # must remain identical in the alternate TX clock replay.
        spi=here/'evidence/tx-select'/('tx4.json' if clock=='txplay4' else 'tx16.json')
        active=json.loads(spi.read_text())[0]['samples'][-1]
        original=json.loads((here.parents[1]/'v10/rf-startup/receiver-cml.json').read_text())[0]['samples'][-1]
        allowed=set('ns hf_on hf_en ring bias cdr pfd hf cs rises falls last off_ns'.split())
        assert all(active[k]==v for k,v in original.items() if k not in allowed)
        assert active['cs']==active['clockmux_ws']==active['tx']==1 and active['ring']==0
        m['hashes'][spi.name]=sha(spi)
        wave,digest=playback(clock)
        old='Vclk CONV_CLK_C VSS PULSE(0 3.3 40n 0.3n 0.3n 12.2n 25n)'
        assert ctl.read_text().count(old)==1
        ctl.write_text(ctl.read_text().replace(old,wave.rstrip()))
        s=inst.read_text()
        for ch in 'iq':
            row,=[l for l in s.splitlines() if l.startswith('Xadc_'+ch+' ')]
            assert row.count(' CONV_CLK_C ')==1
            s=s.replace(row,row.replace(' CONV_CLK_C ',f' clk_{ch} '))
        inst.write_text(s)
        assert text.count('v(CONV_CLK_C)')==2
        text=text.replace('v(CONV_CLK_C)','v(clk_i) v(clk_q)')
        m['codes']={'clk_i':'clk_i','clk_q':'clk_q',**{k:v for k,v in m['codes'].items() if k!='clk'}}
        m.update(adc_clock=clock,clock_trace_sha256=digest,command_ns=-425 if clock=='long16' else 75,clock_tolerance_V=.0002)
    deck.write_text(text)
    m.update(case='connected',clock=clock,stop_ns=400)
    for item in (deck,ctl,inst,Path(__file__)):m['hashes'][item.name]=sha(item)
    (dest/'inputs.json').write_text(json.dumps(m,indent=2)+'\n')
if __name__=='__main__':build(Path(sys.argv[1]),*sys.argv[2:])
