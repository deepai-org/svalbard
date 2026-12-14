"""DC load screen for the provisional v11 NMOS follower (A, B and C)."""
from pathlib import Path
import sys,json,hashlib,subprocess,gzip,tempfile,io
import numpy as np
if not __debug__:raise RuntimeError('assertions required')
here=Path(__file__).resolve().parent
v10=here.parents[1]/'v10'
def build(d,corner,top):
    d.mkdir()
    src=v10/'rf-startup/evidence'/('board-sparse-'+corner)
    m=json.loads((src/'inputs.json').read_text())
    rail=json.loads((src/'metrics.json').read_text())['rx']
    models=(src/'tb.cir').read_text().splitlines()[1:6]
    assert models[-1].startswith('.temp')
    ring=gzip.decompress((v10/'wired-enable/pt_pll_ring.rc.spice.gz').read_bytes()).decode().splitlines()
    txt=['* floor I/V and two-reset-FET DC control',*models,'Vset vc 0 0']
    names=[]
    cases=[('low',rail['min_V']),('high',rail['max_V']),('wired',2.95),('pre',3.3)]
    for name,v in cases:
        suffix='_'+name
        def copydev(num,nodes):
            r,=[x.split() for x in ring if x.startswith('X%d '%num)]
            return ' '.join([r[0]+suffix,*nodes,*r[len(nodes)+1:]])
        R='rail'+suffix
        G='gate'+suffix
        D='drain'+suffix
        mid='mid'+suffix
        T='test'+suffix
        C='control'+suffix
        A='cap'+suffix
        if top is None:
            txt.extend([f'Vs{suffix} {R} 0 {v}',f'Rtop{suffix} {R} {G} 45k',f'Rbot{suffix} {G} 0 60k',
              f'Vm{suffix} {R} {D} 0',f'Xdrive{suffix} {D} {G} vc 0 nfet_03v3 w=2u l=1u',
              f'Vr{suffix} {R} {T} 0',f'Xresetload{suffix} {T} {G} {C} 0 nfet_03v3 w=2u l=1u',
              copydev(225,[C,R,'0','0']),copydev(54,[A,R,'0','0']),copydev(133,[C,A,'0'])])
        else:
            length,width=(2,8) if top==300 else (1,4)
            txt.extend([f'Vs{suffix} {R} 0 {v}',f'Rtop{suffix} {R} {G} {top}k',
              f'Xdiode1{suffix} {G} {G} {mid} 0 nfet_03v3 w=2u l={length}u',
              f'Xdiode2{suffix} {mid} {mid} 0 0 nfet_03v3 w=2u l={length}u',
              f'Vm{suffix} {R} {D} 0',f'Xdrive{suffix} {D} {G} vc 0 nfet_03v3 w={width}u l=1u',
              f'Vr{suffix} {R} {T} 0',f'Xresetload{suffix} {T} {G} {C} 0 nfet_03v3 w={width}u l=1u',
              copydev(225,[C,R,'0','0']),copydev(54,[A,R,'0','0']),copydev(133,[C,A,'0'])])
        names.extend([f'v({G})',f'i(Vm{suffix})',f'v({C})',f'i(Vr{suffix})'])
    txt.extend(['.control','set numdgt=13','set wr_singlescale','dc Vset 0 1.4 0.005','wrdata tran.txt '+' '.join(names),'quit','.endc','.end'])
    deck=('\n'.join(txt)+'\n').encode()
    (d/'tb.cir').write_bytes(deck)
    (d/'inputs.json').write_text(json.dumps(dict(image=m['image'],corner=corner,**(dict(top=top) if top else {}),rails=cases,sha256=hashlib.sha256(deck).hexdigest()),indent=2)+'\n')

def assess(d,save=False):
    info=json.loads((d/'inputs.json').read_text())
    corner=info['corner']
    top=info.get('top')
    with tempfile.TemporaryDirectory() as td:
        fresh=Path(td)/corner
        build(fresh,corner,top)
        for p in fresh.iterdir():assert p.read_bytes()==(d/p.name).read_bytes()
    if save:
        log=(d/'tb.cir.log').read_text()
        assert (d/'sim.exit').read_text().strip()=='0' and 'ngspice-46 done' in log and 'Error:' not in log
        data=(d/'tran.txt').read_bytes()
    else:data=gzip.decompress((d/'tran.txt.gz').read_bytes())
    a=np.loadtxt(io.BytesIO(data))
    assert np.isfinite(a).all() and a.shape==(281,17) and np.max(abs(a[:,0]-np.arange(281)*.005))<1e-8
    result=dict(sha256=hashlib.sha256(data).hexdigest())
    for k,(name,v) in enumerate(info['rails']):
        gate,current,reset,load=a[:,1+k*4:5+k*4].T
        assert np.ptp(gate)<1e-5 and 0<gate.min()<v and np.ptp(reset)<1e-5
        if not top:assert np.max(abs(gate-v*60/105))<1e-5
        ua=current*1e6
        assert np.all(np.diff(ua[ua>.001])<0)
        result[name]=dict(rail_V=v,reset_V=float(reset[-1]),reset_uA=float(load[-1]*1e6),**(dict(gate_V=float(gate[-1]),divider_uA=float((v-gate[-1])*1000/top)) if top else dict(divider_uA=v/105e3*1e6)),
                          source_uA_at_V={str(val):float(ua[round(val*200)]) for val in (.5,.6,.7,.8,.9,1.)},
                          V_at_1uA=float(np.interp(-1,-ua,a[:,0])))
        print(top,corner,name,*(round(x,4) for x in [v,reset[-1],load[-1]*1e6,ua[160],ua[180],ua[200],result[name]['V_at_1uA']]))
    if save:
        target=here/f'dc{top or ""}-{corner}'
        target.mkdir()
        for p in ('inputs.json','tb.cir'):(target/p).write_bytes((d/p).read_bytes())
        (target/'tran.txt.gz').write_bytes(gzip.compress(data,mtime=0))
        (target/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    else:assert result==json.loads((d/'result.json').read_text())
if __name__=='__main__':
    for top in ((None,200,150,300) if len(sys.argv)<3 else [int(sys.argv[2])]):
        for c in ('tt','ss','ff'):
            if len(sys.argv)==1:assess(here/f'dc{top or ""}-{c}')
            else:
                d=Path(sys.argv[1])/f'load{top or ""}-{c}'
                build(d,c,top)
                subprocess.run(['bash',here.parent/'rf/ac.sh',d],check=True)
                assess(d,True)
