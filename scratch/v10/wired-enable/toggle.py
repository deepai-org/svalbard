"""Independent replay of coordinator A's wired C6 toggle diagnostics."""
import gzip,io,json,re,sys
from pathlib import Path
import numpy as np
from replay import here,ref,digest

def analyze(deck,rc,raw,pfd=False):
    cmds=re.findall(r'^\s*\.?tran\s+\S+\s+([0-9.e+-]+)([nup]?)\s',deck,re.M|re.I)
    if len(cmds)!=1:raise ValueError('expected one transient stop')
    number,unit=cmds[0]
    stop=float(number)*dict(n=1,u=1000,p=.001).get(unit.lower(),1e9)
    assert 'wrdata tran.txt v(qck) v(d0) v(d1) v(d2) v(d3) v(vctrl) sup sdn v(ph0) v(holdp) v(ckp0)' in deck
    if pfd:
        paired=(here/'toggle/fw-300/tb.cir').read_text()
        assert paired.count('VPFD pfd 0 0')==1
        assert deck==paired.replace('VPFD pfd 0 0','VPFD pfd 0 3.3')
    else:assert 'VPFD pfd 0 0' in deck
    assert 'VREG vreg 0 2.95' in deck
    assert 'VDD vdd 0 3.3' in deck and '.option temp=27 ' in deck
    corner,=re.findall(r'^\.lib \S+ (typical|ff|ss)$',deck,re.M)
    pulses=[]
    for key,high in [('VEN','3.3'),('VENR','2.95'),('IRB','10u')]:
        row,=re.findall('^'+key+r' .*PWL\((.*)\)',deck,re.M)
        parts=row.split()
        assert len(parts)==14 and parts[1::2]==['0','0',high,high,'0','0',high]
        pulses.append([float(n.removesuffix('n')) for n in parts[::2]])
    assert pulses[0]==pulses[1]==pulses[2]
    assert pulses[0][:5]==[0,2,2.1,6,6.1]
    restart=pulses[0][-2]
    a=np.loadtxt(io.BytesIO(raw))
    t=a[:,0]*1e9
    assert a.shape[1]==12 and np.isfinite(a).all()
    assert 0<=t[0]<.00401 and np.min(np.diff(t))>0 and np.max(np.diff(t))<=.00402
    complete=bool(rc==0 and abs(t[-1]-stop)<.0001)
    out=dict(deck=digest(deck.encode()),trace=digest(raw),rc=rc,stop_ns=stop,end_ns=float(t[-1]),
             corner=corner,complete=complete,restart_ns=restart)
    if not complete:return out
    begin=restart+4
    out.update(window_ns=stop-begin,vctrl_end_V=float(a[-1,6]))
    for label,col,th in [('ph0',9,1.475),('ckp0',11,1.65)]:
        v=a[:,col]
        idx=np.flatnonzero((v[:-1]<=th)&(v[1:]>th))
        times=t[idx]+(th-v[idx])*np.diff(t)[idx]/np.diff(v)[idx]
        edges=times[times>=begin]
        late=edges[edges>=stop-100]
        freq=1000/np.mean(np.diff(late)) if len(late)>1 and stop-begin>=100 else None
        out[label]=dict(edges_ns=edges.round(6).tolist(),count=len(edges),
                        first25=int(sum(edges<=begin+25)),max_gap_ns=float(max(np.diff(np.r_[begin,edges,stop]))),
                        last100_MHz=freq)
    if pfd:
        assert 'VREF refs 0 PULSE(0 3.3 5n 200p 200p 1.313333e-08 2.666667e-08)' in deck
        hold=a[t>=begin,10]
        late_vctrl=a[t>=stop-100,6]
        out['vctrl_last100_V']=[float(min(late_vctrl)),float(max(late_vctrl))]
        out['hold_max_V']=float(max(hold))
        out['hold_released']=bool(max(hold)<.33)
        out['target_MHz']=16/2.666667e-8/1e6
        out['observed_ns']=float(t[-1]-begin)
        out['limitations']=['static rails','ideal enable and bias','no feedback clock trace',
                            'line PLL mode only','less than 300 ns after re-enable']
        for key in ['ph0','ckp0']:
            rate=out[key]['last100_MHz']
            out[key]['within_one_percent']=bool(rate is not None and abs(rate/out['target_MHz']-1)<=.01)
    return out

def check(case,src=None):
    dst=here/'toggle'/case
    pfd=case=='fw-300-pfd'
    if src:
        d=src/case
        for name,h in ref['inputs'].items():
            if name.endswith('.spice'):assert digest((d/name).read_bytes())==h
        raw=(d/'tran.txt').read_bytes()
        deck=(d/'tb.cir').read_text()
        rc=int(re.search(r'^rc=(\d+)$',(d/'docker-rc.txt').read_text(),re.M)[1])
        report=analyze(deck,rc,raw,pfd)
        if case=='fw-toggle':
            # This runner failed while serializing its result after simulation.
            assert 'not JSON serializable' in (d/'run.out').read_text()
            extended=deck.replace('tran 5p 45n','tran 5p 300n')
            assert digest(extended.encode())==json.loads((src/'fw-300/result.json').read_text())['deck']
        else:assert report['deck']==json.loads((d/'result.json').read_text())['deck']
        assert report['complete']==(case!='fw-toggle-ff')
        if not report['complete']:assert 'Timestep too small' in (d/'tb.cir.log').read_text()
        dst.mkdir(parents=True,exist_ok=True)
        (dst/'tb.cir').write_text(deck)
        (dst/'tran.txt.gz').write_bytes(gzip.compress(raw,compresslevel=3,mtime=0))
        (dst/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    saved=json.loads((dst/'report.json').read_text())
    for name,h in ref['inputs'].items():
        if name.endswith('.spice'):assert digest(gzip.decompress((here/(name+'.gz')).read_bytes()))==h
    deck=(dst/'tb.cir').read_text()
    raw=gzip.decompress((dst/'tran.txt.gz').read_bytes())
    result=analyze(deck,saved['rc'],raw,pfd)
    assert result==saved
    if case=='fw-toggle-ff':assert not analyze(deck,0,raw)['complete']
    print(case,result['end_ns'],result['complete'],[(v['count'],v['first25'],v['last100_MHz']) for v in (result.get(n) for n in ('ph0','ckp0')) if v])

if __name__=='__main__':
    if sys.argv[1:2]==['--archive']:
        for case in sys.argv[3:]:check(case,Path(sys.argv[2]))
    else:
        for case in ('fw-1us','fw-300','fw-300-pfd','fw-toggle','fw-toggle-ff','fw-toggle-ff2','fw-toggle-ss'):
            check(case)
