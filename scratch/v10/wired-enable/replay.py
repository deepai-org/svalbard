"""Replay the two wired C6 enable sensitivities launched during v9."""
import gzip,hashlib,io,json,re,sys
from pathlib import Path
import numpy as np
here=Path(__file__).resolve().parent
repo=here.parents[2]
ring=repo/'scratch/v9/cross-verification/ring'
pnl=repo/'projects/programmable_transceiver_platform/integration/macro/wired/pt_digital_macro.pnl.v'
base=ring/'startup/new-rc/startup.json'
ref=json.loads(base.read_text())

def digest(data):return hashlib.sha256(data).hexdigest()

def inputs(src,case,save):
    cfg=json.loads((src/'inputs.json').read_text())
    snapshot=json.loads((src/'verified-inputs.json').read_text())
    hashes={Path(k).name:v for k,v in snapshot['files'].items()}
    assert cfg['case']==case and case in ('min','max')
    assert hashes['startup.json']==cfg['base']==digest(base.read_bytes())
    assert snapshot['image']==ref['image']
    assert hashes['top_'+case+'.spef']==cfg['spef']
    assert hashes[pnl.name]==cfg['pnl']
    for path in [pnl,src/'tb.cir',src/'inputs.json',ring/'routed_enable.py',ring/'verify_enable.py']:
        assert digest(path.read_bytes())==hashes[path.name]
    for name,sha in ref['inputs'].items():
        if not name.endswith('.spice'):continue
        dest=here/(name+'.gz')
        if save:
            data=(src/name).read_bytes()
            assert digest(data)==sha
            if not dest.exists():dest.write_bytes(gzip.compress(data,mtime=0))
        assert digest(gzip.decompress(dest.read_bytes()))==sha==hashes[name]
    deck=(src/'tb.cir').read_text()
    assert digest(deck.encode())==cfg['deck']
    assert 'tran 5p 45n 0 4p uic' in deck
    assert 'XENBUF ensr enr_src vdd vdd 0 0 gf180mcu_fd_sc_mcu7t5v0__buf_1' in deck
    assert 'wrdata tran.txt v(qck) v(d0) v(d1) v(d2) v(d3) v(vctrl) sup sdn v(ph0) v(holdp) v(ckp0) v(enr_src) v(enr) v(enr_bias)' in deck
    rc=[s.split() for s in deck.splitlines() if s.startswith('Reroute')]
    cap=[s.split() for s in deck.splitlines() if s.startswith('Ceroute')]
    assert len(rc)==cfg['resistors']
    assert abs(sum(float(s[3].removesuffix('p')) for s in cap)-cfg['pF'])<1e-8
    nodes={'enr_src'}
    for _ in rc:
        for _,a,b,v in rc:
            if a in nodes or b in nodes:nodes.update((a,b))
    assert {'enr','enr_bias'}<=nodes and len(nodes)==len(rc)+1
    return cfg

def metrics(raw,cfg):
    data=np.loadtxt(io.BytesIO(raw))
    t=data[:,0]
    assert data.shape[1]==15 and np.isfinite(data).all()
    assert 0<=t[0]<4.01e-12 and abs(t[-1]-45e-9)<1e-13
    assert 0<np.min(np.diff(t)) and np.max(np.diff(t))<4.01e-12
    result=dict(cfg,wave=digest(raw))
    for key,col in [('ph0',9),('ckp0',11),('source',12),('enable',13),('bias_enable',14)]:
        v=data[:,col]
        high=v>(1.475 if col==9 else 1.65)
        rises=np.flatnonzero(~high[:-1]&high[1:])+1
        result[key]=dict(edges_ns=(t[rises]*1e9).tolist(),swing_V=float(np.ptp(v[t>20e-9])),final_V=float(v[-1]))

    return result

def diagnose(actual,raw):
    # Archive a valid solve even when the electrical response fails.
    a=np.loadtxt(io.BytesIO(raw))
    t=a[:,0]*1e9
    bad=[]
    times={}
    for key,col in [('source',12),('enable',13),('bias_enable',14)]:
        v=a[:,col]
        rises=actual[key]['edges_ns']
        if len(rises)!=1 or not 2<rises[0]<20 or v[-1]<=1.65:bad.append(key+' timing')
        times[key]={}
        for th in [1.475,1.65,2.655,2.97]:
            hits=np.flatnonzero((t>=2)&(v>th))
            times[key][str(th)]=float(t[hits[0]]) if len(hits) else None
    start=times['enable']['1.65']
    counts={}
    for key in ['ph0','ckp0']:
        counts[key]=sum(start is not None and e>start for e in actual[key]['edges_ns'])
        if not counts[key]:bad.append(key+' no post-enable rises')
    return dict(first_above_ns=times,post_enable_rises=counts,screen_failures=bad)

def check(case,root=None,prepare=False):
    dest=here/case
    src=root/'enable'/case if root else dest
    cfg=inputs(src,case,bool(root))
    if root:
        dest.mkdir(exist_ok=True)
        for name in ['tb.cir','inputs.json','verified-inputs.json']:
            (dest/name).write_bytes((src/name).read_bytes())
    if prepare:return
    if root:
        assert (root/f'verify-{case}.exit').read_text().strip()=='0'
        raw=(src/'tran.txt').read_bytes()
    else:raw=gzip.decompress((dest/'tran.txt.gz').read_bytes())
    report=json.loads((src/'verified.json').read_text())
    actual=metrics(raw,cfg)
    assert actual=={k:v for k,v in report.items() if k!='cli_timeout'}
    if root:
        (dest/'verified.json').write_bytes((src/'verified.json').read_bytes())
        (dest/'tran.txt.gz').write_bytes(gzip.compress(raw,mtime=0))
    screen=diagnose(actual,raw)
    if root:(dest/'screen.json').write_text(json.dumps(screen,indent=2)+'\n')
    else:assert screen==json.loads((dest/'screen.json').read_text())
    print(case,actual['enable']['edges_ns'],screen['post_enable_rises'],screen['screen_failures'])

if __name__=='__main__':
    if len(sys.argv)==1:
        for case in ('min','max'):check(case)
    else:
        action,folder,case=sys.argv[1:]
        assert action in ('--prepare','--archive')
        check(case,Path(folder),action=='--prepare')
