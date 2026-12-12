"""Recover ADC apertures, completions and signed codes. Clock and source are ideal."""
from pathlib import Path
import gzip, hashlib, io, json, subprocess, sys, tempfile
import numpy as np
here=Path(__file__).resolve().parent

def edges(t,x,rising):
    a=x>1.65
    idx=np.flatnonzero((~a[:-1]&a[1:]) if rising else (a[:-1]&~a[1:]))
    return t[idx]+(1.65-x[idx])*np.diff(t)[idx]/np.diff(x)[idx]

def frames(t,x,ch):
    clocks=edges(t,x['clk'],True)
    assert len(clocks)>=34 and np.max(abs(np.diff(clocks)-25))<.1
    gates={b:edges(t,x['x'+ch+'.sample_'+b],False) for b in 'ab'}
    dones={b:edges(t,x[ch+'_done'+('b' if b=='b' else '')],True) for b in 'ab'}
    rows=[]
    for i,clock in enumerate(clocks[:32]):
        falls=[(b,v) for b in 'ab' for v in gates[b] if clock<v<clocks[i+1]]
        row=dict(cycle=i,clock_ns=float(clock),bank=None,done_ns=None,code=None)
        rows.append(row)
        if len(falls)!=1:continue
        bank,fall=falls[0]
        done=[d for d in dones[bank] if fall<d<clocks[i+2]]
        row.update(bank=bank,sample_ns=float(fall),input_V=float(np.interp(fall,t,x[ch+'p']-x[ch+'n'])))
        if len(done)!=1:continue
        suffix='b' if bank=='b' else ''
        k=t.searchsorted(clocks[i+2]+2.85)
        word=sum(1<<j for j in range(10) if x[f'{ch}_code{suffix}{j}'][k]>1.65)
        row.update(done_ns=float(done[0]),code=(word+512)%1024-512,
                   overload=bool(x[ch+'_overload'+suffix][k]>1.65))
    return rows

def tone(y):
    a=np.array(y,dtype=float)
    assert a.shape==(24,) and np.isfinite(a).all()
    z=np.fft.rfft(a-a.mean())/12
    return dict(amplitude=float(abs(z[3])),phase_deg=float(np.angle(z[3],deg=True)),
                peak_bin=int(abs(z[1:]).argmax()+1),dc=float(a.mean()))

def score(rows):
    outcome={}
    for ch in 'iq':
        active=rows[ch][8:]
        if any(r['code'] is None or r['overload'] for r in active):return {'failure':ch+' conversion'}
        if any(a['bank']==b['bank'] for a,b in zip(active,active[1:])):return {'failure':ch+' interleave'}
        outcome[ch]={kind:tone([r[kind] for r in active]) for kind in ['code','input_V']}
    for kind in ['code','input_V']:
        outcome[kind+'_q_minus_i_deg']=(outcome['q'][kind]['phase_deg']-outcome['i'][kind]['phase_deg']+180)%360-180
    return outcome

def compare(results):
    errors=[]
    for case,stats in results.items():
        if 'failure' in stats:errors.append(case+' '+stats['failure'])
    if errors:return errors
    for case,expected in [('plus',-90),('minus',90)]:
        item=results[case]
        for kind in ['code','input_V']:
            if abs(item[kind+'_q_minus_i_deg']-expected)>10:errors.append(case+' '+kind+' phase')
            for ch in 'iq':
                signal=item[ch][kind]
                if signal['peak_bin']!=3:errors.append(case+' '+ch+' '+kind+' frequency')
                if signal['amplitude']<=results['mute'][ch][kind]['amplitude']:
                    errors.append(case+' '+ch+' '+kind+' muted comparison')
    return errors

def read(path,archive=False):
    info=json.loads((path/'inputs.json').read_text())
    mode=info['mode']
    with tempfile.TemporaryDirectory() as tmp:
        fresh=Path(tmp)/'deck'
        subprocess.run([sys.executable,'-B',str(here/'inject.py'),str(fresh),mode],check=True)
        for p in fresh.iterdir():
            if archive or p.name in ('inputs.json','tb.cir'):
                assert p.read_bytes()==(path/p.name).read_bytes(),p
    if archive:
        assert (path/'sim.exit').read_text().strip()=='0'
        assert 'No. of Data Rows' in (path/'tb.cir.log').read_text()
        data=(path/'tran.txt').read_bytes()
    else:data=gzip.decompress((path/'tran.txt.gz').read_bytes())
    a=np.loadtxt(io.BytesIO(data))
    t=a[:,0]*1e9
    assert np.isfinite(a).all() and t[0]<.01 and abs(t[-1]-895)<.001
    assert min(np.diff(t))>0 and max(np.diff(t))<.051
    x=dict(zip(info['columns'],a[:,1:].T,strict=True))
    rows={ch:frames(t,x,ch) for ch in 'iq'}
    report=dict(sha256=hashlib.sha256(data).hexdigest(),frames=rows,score=score(rows))
    if archive:
        out=here/'evidence'/mode
        out.mkdir(exist_ok=True,parents=True)
        for name in ('tb.cir','inputs.json'):(out/name).write_bytes((path/name).read_bytes())
        (out/'tran.txt.gz').write_bytes(gzip.compress(data,compresslevel=3,mtime=0))
        (out/'capture.json').write_text(json.dumps(report,indent=2)+'\n')
    else:assert report==json.loads((path/'capture.json').read_text())
    print(mode,report['score'])
    return report['score']

def selftest():
    t=np.arange(0,895,.05)
    x={'clk':3.3*((t>=40)&((t-40)%25<12.5))}
    stats={}
    for mode,sign in [('plus',1),('minus',-1),('mute',0)]:
        rows={}
        for ch in 'iq':
            angle=t*np.pi/100
            x[ch+'p']=1.65+.2*(abs(sign)*np.cos(angle) if ch=='i' else sign*np.sin(angle))
            x[ch+'n']=3.3-x[ch+'p']
            for bank,offset in [('a',40),('b',65)]:
                suffix='' if bank=='a' else 'b'
                x[f'x{ch}.sample_{bank}']=3.3*((t>=offset)&((t-offset)%50<6))
                x[ch+'_done'+suffix]=3.3*((t>=offset+37)&((t-offset-37)%50<5))
                x[ch+'_overload'+suffix]=t*0
                sample_time=offset+6+50*np.floor((t-offset-50)/50)
                codes=np.round(np.interp(sample_time,t,(x[ch+'p']-x[ch+'n'])*500)).astype(int)
                for bit in range(10):x[f'{ch}_code{suffix}{bit}']=3.3*((codes>>bit)&1)
            rows[ch]=frames(t,x,ch)
        stats[mode]=score(rows)
    assert compare(stats)==[]
    assert compare(dict(stats,minus=stats['plus']))
    assert compare(dict(stats,plus=stats['mute']))
    assert compare(dict(stats,mute=stats['plus']))
    x['i_done']*=0
    rows['i']=frames(t,x,'i')
    assert 'failure' in score(rows)
    print('Synthetic signed codes, reversal, mute and missing completion checks passed')

if __name__=='__main__':
    selftest()
    if sys.argv[1:2]==['--archive']:read(Path(sys.argv[2]),True)
    elif sys.argv[1:2]!=['--selftest']:
        bad=compare({mode:read(here/'evidence'/mode) for mode in ('plus','minus','mute')})
        if bad:sys.exit(str(bad))
