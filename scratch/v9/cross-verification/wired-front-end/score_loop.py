"""Check recovered words against nonzero PRBS7 over every cyclic rotation."""
from pathlib import Path
import gzip
import hashlib
import json
import re
import sys
import numpy as np

if not __debug__:
    raise RuntimeError('Checks require assertions')
here = Path(__file__).resolve().parent
names = ('FL_tt','NEG_swap_tt','FL_tt_slrc')

def digest(p):
    with p.open('rb') as fd:
        return hashlib.file_digest(fd,'sha256').hexdigest()

def sequence_errors(bits):
    seq = [True]*7
    for _ in range(120):
        seq.append(seq[-7]^seq[-6])
    indices = (np.arange(len(bits))[None,:]+np.arange(127)[:,None])%127
    errors = np.count_nonzero(np.array(seq)[indices]!=bits,axis=1)
    return int(errors.min()),int(errors.argmin())

def controls():
    x = [True]*7
    for _ in range(127*16-7):
        x.append(x[-7]^x[-6])
    x = np.array(x)
    assert sequence_errors(x)==(0,0)
    assert sequence_errors(~x)[0]>0 and sequence_errors(np.zeros_like(x))[0]>0
    x[-8] ^= True
    assert sequence_errors(x)[0]==1

def test_deck(name,n5=False):
    original=gzip.decompress((here/'word-decks'/(name+'.cir.gz')).read_bytes())
    if not n5:
        return original
    assert name=='FL_tt_slrc'
    model=here.parents[3]/'projects/programmable_transceiver_platform/analog/wired_rx/generated/slicer.rc.spice'
    ports,=[row.split()[2:] for row in model.read_text().replace('\n+',' ').splitlines() if row.startswith('.subckt pt_slicer ')]
    source=original.decode()
    inst,=[line for line in source.splitlines() if line.startswith('XSL ') and line.endswith(' pt_slicer')]
    actual=inst.split()[1:-1]
    assert len(ports)==len(actual)
    expected={f'trim_{lane}{i}_n{b}' for i in range(4) for lane in 'de' for b in (0,2)}
    assert sorted(k for k in ports if k in expected)==sorted(expected)
    for i,k in enumerate(ports):
        if k in expected:
            assert actual[i]=='0'
            actual[i]='vdd'
    return source.replace(inst,'XSL '+' '.join(actual)+' pt_slicer').encode()

def capture(src,name,out,n5=False):
    root=src/(('n5-loop-' if n5 else 'word-loop-')+name)
    work=root/'runs'/name
    info=json.loads((root/'completion.json').read_text())
    assert info['case']==name and info['expected_pass']==(name!='NEG_swap_tt')
    for p,h in info['hashes'].items():
        assert digest(Path(p))==h,p
    deck=(work/'tb.cir').read_bytes()
    assert deck==test_deck(name,n5)
    stop=float(re.search(rb'^tran 5p (\S+) 0 4p uic$',deck,re.M)[1])
    d=np.loadtxt(work/'tran.txt')
    t=d[:,0]
    assert d.shape[1]==12 and np.isfinite(d).all()
    assert t[0]<5e-12 and abs(t[-1]-stop)<1e-12 and np.diff(t).min()>0 and np.diff(t).max()<=4.1e-12
    def rises(col,level):
        v=d[:,col]-level
        ids=np.flatnonzero((v[:-1]<0)&(v[1:]>=0))
        return t[ids]-v[ids]*np.diff(t)[ids]/np.diff(v)[ids]
    q=rises(1,1.65)
    period=np.median(np.diff(q))
    times=q[1:-1,None]+period*np.array([-.05,-.05,.45,.45])
    index=np.searchsorted(t,times)
    assert index.min()>0 and index.max()<len(t)
    direct=d[index,np.arange(2,6)]
    linear=np.column_stack([np.interp(times[:,col],t,d[:,col+2]) for col in range(4)])
    out.mkdir(exist_ok=True,parents=True)
    np.savez_compressed(out/'events.npz',q=q,ph=rises(9,1.475),ck=rises(11,1.65),
                        direct=direct,linear=linear,hold_min=d[t>75e-9,10].min(),
                        end=t[-1],rows=len(t))
    for p in (root/'completion.json',root/'inputs.json',work/'result.json'):
        (out/p.name).write_bytes(p.read_bytes())
    (out/'events.sha256').write_text(digest(out/'events.npz')+'  events.npz\n')

def score(out,n5=False):
    r=json.loads((out/'result.json').read_text())
    info=json.loads((out/'completion.json').read_text())
    name=info['case']
    assert name in names and name==r['case']
    assert r['samplers']==('rc' if name=='FL_tt_slrc' else 'beh')
    assert info['expected_pass']==(name!='NEG_swap_tt')
    source=json.loads((out/'inputs.json').read_text())['inputs']
    sl,=[h for path,h in source.items() if path.endswith('/word-max/runs/sl_FE_tt.npz')]
    assert sl==digest(here/'word-max/sl_FE_tt.npz')
    if name=='FL_tt_slrc':
        model=here.parents[3]/'projects/programmable_transceiver_platform/analog/wired_rx/generated/slicer.rc.spice'
        observed,=[h for path,h in source.items() if path.endswith('/slicer.rc.spice')]
        assert observed==digest(model)
        deck=test_deck(name,n5).decode()
        assert '.include slicer.rc.spice' in deck
        x,=[l.split()[1:-1] for l in deck.splitlines() if l.startswith('XSL ') and l.endswith(' pt_slicer')]
        ports,=[row.split()[2:] for row in model.read_text().replace('\n+',' ').splitlines() if row.startswith('.subckt pt_slicer ')]
        trims={k:v for k,v in zip(ports,x,strict=True) if k.startswith('trim_')}
        assert len(trims)==80
        assert all(v==('vdd' if n5 and k.endswith(('_n0','_n2')) else '0')
                   for k,v in trims.items())
        assert list(trims.values()).count('vdd')==(16 if n5 else 0)
    hashes={Path(p).name:h for p,h in info['hashes'].items()}
    assert all(digest(out/p)==hashes[p] for p in ('inputs.json','result.json'))
    assert hashlib.sha256(test_deck(name,n5)).hexdigest()==hashes['tb.cir']
    assert digest(out/'events.npz')==(out/'events.sha256').read_text().split()[0]
    assert r['vstart_cal']==json.loads((out/'inputs.json').read_text())['trim']
    assert r['rail_v']==3.3 and r['vreg_v']==2.95 and r['line_rate_bps']==2400720000
    assert r['thold']==25e-9 and r['settle']==650e-9 and r['tvote']==450e-9
    with np.load(out/'events.npz') as f:
        q,ph,ck=(f[k] for k in ('q','ph','ck'))
        assert all(np.diff(a).min()>0 for a in (q,ph,ck))
        assert abs(float(f['end'])-1.549e-6)<1e-12 and abs(float(f['end'])-info['endpoint_s'])<1e-15
        window=np.repeat(q[:-2]>675e-9,4)
        bits=(f['direct']>1.65).ravel()
        interp=(f['linear']>1.65).ravel()
        errors=np.count_nonzero((bits[7:]^bits[:-7]^bits[1:-6])&window[7:])
        assert errors==r['bit_errors'] and window.sum()==r['bits_checked']>=2000
        count,rotation=sequence_errors(bits[window])
        pattern=[1]*7
        for _ in range(120):
            pattern.append(pattern[-7]^pattern[-6])
        wrong=np.flatnonzero(bits[window]!=np.array(pattern)[(np.arange(window.sum())+rotation)%127])
        assert len(wrong)==count
        pe=ck[ck>675e-9]*r['line_rate_bps']%1
        phase=float(np.ptp((pe-np.angle(np.mean(np.exp(2j*np.pi*pe)))/(2*np.pi)+.5)%1))
        assert abs(phase-r['sample_phase_pkpk_ui'])<1e-8 and len(pe)==r['ckp0_edges_checked']
        for start,end,key in ((350e-9,450e-9,'f_prevote_err_ppm'),(r['T']-400e-9,r['T'],'f_end_err_ppm')):
            edges=ph[(ph>=start)&(ph<end)]
            ppm=((len(edges)-1)/np.ptp(edges)*4/r['line_rate_bps']-1)*1e6
            assert abs(ppm-r[key])<1e-5
        assert abs(float(f['hold_min'])-r['holdp_min_after'])<1e-8
        passed=bool(errors==0 and abs(ppm)<300 and phase<.35 and f['hold_min']>2.9)
        assert passed==r['pass']
        return dict(case=name,source_sha256=hashes['tran.txt'],rows=int(f['rows']),checked=int(window.sum()),
                   mismatch_positions_mod127=np.unique(wrong%127).tolist(),recurrence_errors=int(errors),best_rotation=rotation,bit_mismatches=count,
                   interpolated_mismatches=sequence_errors(interp[window])[0],
                   phase_span_ui=phase,end_ppm=float(ppm),bench_pass=passed,
                   nonzero_prbs_pass=passed and count==0,expected_pass=name!='NEG_swap_tt')

if __name__=='__main__':
    controls()
    cases=(*names,'FL_tt_slrc_n5')
    for name in sys.argv[1:] or cases:
        assert name in cases
        out=here/'loop-results'/name
        result=score(out,n5=name=='FL_tt_slrc_n5')
        assert result==json.loads((out/'score.json').read_text())
        print(json.dumps(result,indent=2))
