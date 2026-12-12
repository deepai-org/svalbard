"""Measure RF and beat phasors at each boundary, including actual mixer terminals."""
from collections import Counter
import numpy as np
from capture import frames,score
from receive import old

def phasor(t,v,mhz):
    # Three complete 5 MHz periods, no leakage from the 2.4 GHz LO.
    step=.008
    grid=240+step*np.arange(75000)
    assert t[0]<240 and t[-1]>grid[-1]
    y=np.interp(grid,t,v)
    return complex(2*np.mean(y*np.exp(-2j*np.pi*mhz*grid/1000)))

def iq(t,iv,qv,mhz):
    i,q=[phasor(t,v,mhz) for v in (iv,qv)]
    return dict(i_peak_V=abs(i),q_peak_V=abs(q),
                q_minus_i_deg=float(np.angle(q*i.conjugate(),deg=True)))

def paths(ch):
    rows=[line.split() for line in (old/f'rxmix_{ch}_det.spice').read_text().replace('\n+',' ').splitlines() if line.strip()]
    count=Counter()
    for row in rows:
        if not row[0].startswith('X') or row[2] not in ['lo_p','lo_n']:continue
        assert row[4:6]==['VSS','nfet_03v3']
        rf,x=sorted([row[1],row[3]])
        assert rf in ('rf_p','rf_n') and x in ('x_p','x_n')
        count[row[2],rf,x]+=1
    assert len(count)==4 and set(count.values())=={6}
    return count

def off(t,x):
    result={}
    # 1,440 periods in the common 600 ns observation window.
    edges=t.searchsorted(240+np.arange(1441)/2.4)
    assert min(np.diff(edges))>=39 and max(np.diff(t))<=.01041
    for ch in 'iq':
        for gate,rf,other in paths(ch):
            drive=x['l'+ch+gate[-1]]-np.minimum(x['rfo_'+rf[-1]+'_mx' if ch=='i' else 'rfq_'+rf[-1]+'_mx'],x['x'+ch+'.'+other])
            y=drive[edges[0]:edges[-1]]
            indices=edges[:-1]-edges[0]
            bot=np.minimum.reduceat(y,indices)
            top=np.maximum.reduceat(y,indices)
            result[ch+'_'+gate+'_'+rf]=dict(periods=len(bot),misses=int(sum(bot>.50)),
                highest_minimum_V=float(max(bot)),lowest_peak_V=float(min(top)))
    assert len(result)==8
    return result

def analyze(meta,adc,analog):
    offset=1000 if meta['phase']=='settled' else 0
    t=adc[:,0]*1e9-offset
    a=analog[:,0]*1e9-offset
    assert np.isfinite(adc).all() and np.isfinite(analog).all()
    assert np.all(np.diff(t)>0) and np.all(np.diff(a)>0)
    assert abs(t[0])<.01 and abs(t[-1]-895)<.01 and np.max(np.diff(t))<.01041
    assert abs(a[0])<.01 and abs(a[-1]-895)<.01
    x=dict(zip(meta['analog_nodes'],analog[:,1:].T,strict=True))
    pins=dict(zip(meta['codes'],adc[:,1:].T,strict=True))
    rows={ch:frames(t,pins,ch) for ch in 'iq'}
    result=dict(sample_MHz=40,cycles=rows,adc=score(rows),switches=off(a,x))
    result['lo']=iq(a,x['lip']-x['lin'],x['lqp']-x['lqn'],2400)
    result['rf_peak_V']=abs(phasor(a,x['s'],2400+5*meta['sense']))
    for stage,pair in [('mixer','BB{}_RX_{}_drv'),('filter_pin','BB{}_RX_{}_rcv'),('filter_core','BB{}_INJ_{}')]:
        result[stage]=iq(a,*[x[pair.format(c,'P')]-x[pair.format(c,'N')] for c in 'IQ'],5)
    result['adc_pin']=iq(t,pins['ip']-pins['in'],pins['qp']-pins['qn'],5)
    return result

def selftest():
    t=np.arange(0,895.001,.008)
    angle=2*np.pi*2.4*t
    z=np.zeros_like(t)
    x={}
    for c in 'iq':
        for leg,sign in [('p',1),('n',-1)]:
            x['l'+c+leg]=2.+sign*np.sin(angle)
            x[('rfo_' if c=='i' else 'rfq_')+leg+'_mx']=z+1.5
            x['x'+c+'.x_'+leg]=z+1.5
    assert all(s['misses']==0 for s in off(t,x).values())
    x['lip'][:]=2.4
    assert sum(s['misses'] for s in off(t,x).values())==2*1440
    for sense in (-1,1):
        rf=np.sin(angle+sense*2*np.pi*.005*t)
        p=iq(t,rf*np.sin(angle),-rf*np.cos(angle),5)
        assert abs(p['q_minus_i_deg']-90*sense)<.01 and abs(p['i_peak_V']-.5)<1e-6
    print('Checked all eight switch banks, a stuck gate and both sideband signs')

if __name__=='__main__':selftest()
