"""R5 diagnostic. Preserve missing clocks or conversions and report each failure."""
import numpy as np
from r5 import here
from stages import paths
from capture import edges
def decode(t,x,ch):
    clock=x['clk'] if 'clk' in x else x['clk_'+ch]
    clk=edges(t,clock,True)
    falls={b:edges(t,x['x'+ch+'.sample_'+b],False) for b in 'ab'}
    dones={b:edges(t,x[ch+'_done'+('b' if b=='b' else '')],True) for b in 'ab'}
    records=[]
    for i,r in enumerate(clk):
        f=dict(clock_ns=float(r),code=None)
        records.append(f)
        if i+1==len(clk):continue
        events=[(b,u) for b in 'ab' for u in falls[b] if r<u<clk[i+1]]
        if len(events)!=1:continue
        bank,ap=events[0]
        f.update(bank=bank,sample_ns=float(ap),input_V=float(np.interp(ap,t,x[ch+'p']-x[ch+'n'])))
        if i+2>=len(clk) or clk[i+2]+2.85>=t[-1]:continue
        done=[u for u in dones[bank] if ap<u<clk[i+2]]
        if len(done)!=1:continue
        suffix='b' if bank=='b' else ''
        k=t.searchsorted(clk[i+2]+2.85)
        bits=[x[f'{ch}_code{suffix}{j}'][k] for j in range(10)]
        word=sum(1<<j for j,y in enumerate(bits) if y>1.65)
        ov=x[ch+'_overload'+suffix][k]
        f.update(done_ns=float(done[0]),code=(word+512)%1024-512,overload=bool(ov>1.65),
                 ambiguous=any(.66<y<2.64 for y in [*bits,ov]))
    periods=np.diff(clk)
    return dict(rows=records,rises=len(clk),periods_ns=periods.tolist(),
                MHz=float(1000/np.mean(periods)) if len(periods) else None)
def fit(t,y,parity=None):
    w=np.pi*.01*np.array(t)
    cols=[np.cos(w),np.sin(w),np.ones(len(w))]
    if parity is not None:cols.append(parity)
    mat=np.stack(cols,axis=1)
    co,_,rank,s=np.linalg.lstsq(mat,y,rcond=None)
    if rank!=len(cols) or s[0]/s[-1]>10:return None
    z=complex(co[0],-co[1])
    return dict(peak=float(abs(z)),phase=float(np.angle(z,deg=True)),dc=float(co[2]),
                residual_rms=float(np.mean((np.asarray(y)-mat@co)**2)**.5))
def iq(i,q):
    return dict(i=i,q=q,q_minus_i_deg=(q['phase']-i['phase']+180)%360-180)
def score(adc):
    measures={}
    failures=[]
    for ch in 'iq':
        channel=adc[ch]
        rows=channel['rows']
        valid=rows[:-2]
        if len(valid)<8:failures.append(ch+' fewer than 8 complete clock intervals')
        if any(abs(p-25)>.1 for p in channel['periods_ns']):failures.append(ch+' irregular or wrong clock')
        if len(valid)<8:continue
        active=valid[-8:]
        if any(f['code'] is None or f['overload'] or f['ambiguous'] for f in active):
            failures.append(ch+' missing, overloaded or ambiguous conversion')
            continue
        if any(l['bank']==r['bank'] for l,r in zip(active,active[1:])):
            failures.append(ch+' interleave')
            continue
        times=[f['sample_ns'] for f in active]
        par=[1 if f['bank']=='a' else -1 for f in active]
        for name in ('input_V','code'):
            value=fit(times,[f[name] for f in active],par)
            if value is None:
                failures.append(ch+' insufficient phase coverage')
                continue
            measures.setdefault(name,{})[ch]=value
    return dict(failures=failures,tones={k:iq(**v) for k,v in measures.items() if len(v)==2})
def analyze(meta,a,b):
    assert a.shape[0]==b.shape[0] and np.isfinite(a).all() and np.isfinite(b).all()
    t=a[:,0]*1e9
    assert np.array_equal(a[:,0],b[:,0]) and abs(t[0])<1e-6 and abs(t[-1]-400)<.009
    assert min(np.diff(t))>0 and max(np.diff(t))<.00801
    pins=dict(zip(meta['codes'],a[:,1:].T,strict=True))
    analog=dict(zip(meta['analog_nodes'],b[:,1:].T,strict=True))
    adc={ch:decode(t,pins,ch) for ch in 'iq'}
    result=dict(adc=adc,**score(adc),clock=meta['clock'],stimulus=meta['stimulus'],switches={})
    w=(t>=200)&(t<400)
    idx=t.searchsorted(200+np.arange(481)/2.4)
    for ch in 'iq':
        for gate,rf,other in paths(ch):
            rfnode=('rfo_' if ch=='i' else 'rfq_')+rf[-1]+'_mx'
            v=analog['l'+ch+gate[-1]]-np.minimum(analog[rfnode],analog['x'+ch+'.'+other])
            bot=np.minimum.reduceat(v[:idx[-1]],idx[:-1])
            result['switches'][ch+'_'+gate+'_'+rf]=dict(periods=len(bot),misses=int(sum(bot>.5)),max_min_V=float(max(bot)))
    result['rf_peak_V']=float(abs(2*np.mean(analog['s'][w]*np.exp(-2j*np.pi*(2.4+.005*meta['sense'])*t[w]))))
    for label,pair in [('mixer','BB{}_RX_{}_drv'),('filter','BB{}_INJ_{}')]:
        result[label]=iq(*(fit(t[w],(analog[pair.format(ch,'P')]-analog[pair.format(ch,'N')])[w]) for ch in 'IQ'))
    result['adc_pin']=iq(*(fit(t[w],(pins[ch+'p']-pins[ch+'n'])[w]) for ch in 'iq'))
    if meta['clock']=='ideal':result['failures'].append('ideal clock')
    return result
def compare(cases):
    assert set(cases)=={'plus','minus','mute'} and len({m['clock'] for m in cases.values()})==1
    errors=[k+' '+e for k,m in cases.items() for e in m['failures']]
    gains={}
    # The Q LO lags by 90 degrees. Upper-sideband Q therefore leads I.
    for k,desired in [('plus',90),('minus',-90)]:
        case=cases[k]
        assert case['stimulus']==k and case['rf_peak_V']>.028
        assert cases['mute']['stimulus']=='mute' and cases['mute']['rf_peak_V']<1e-8
        for name in ['mixer','filter','adc_pin','input_V','code']:
            def pick(c):return c['tones'].get(name) if name in ('code','input_V') else c[name]
            tone=pick(case);mute=pick(cases['mute'])
            if tone is None or mute is None:
                errors.append(k+' '+name+' comparison unavailable')
                continue
            gains[k+' '+name]=[tone[ch]['peak']/case['rf_peak_V'] for ch in 'iq']
            for ch in 'iq':
                if tone[ch]['peak']<=mute[ch]['peak']:errors.append(k+' '+name+' '+ch+' below or at mute')
            if abs(tone['q_minus_i_deg']-desired)>10:errors.append(k+' '+name+' phase')
    return dict(failures=errors,gain_per_V=gains)
