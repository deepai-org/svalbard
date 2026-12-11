"""Wired ring EN sensitivity. Keep C6 static 10 uA bias, ground coupling aggressors.
Omit core_bias and antenna input capacitances absent from SPEF. No firmware claim."""
from pathlib import Path
import sys, json, hashlib, shutil, re, subprocess
import numpy as np
sys.path.insert(0,'/home/ubuntu/svalbard-coord/scratch/v6/wrx01')
import cl6 as c
root=Path(__file__).resolve().parent
case=sys.argv[1]
assert case in ('max','min')
src=root/'startup/new-rc'
out=root/'enable'/case
out.mkdir(parents=True)
info=json.loads((src/'startup.json').read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for name,h in info['inputs'].items():
    if name.endswith('.py'):continue
    assert sha(src/name)==h
    shutil.copy(src/name,out/name)
spef=root.parents[1]/f'killers/k4/wired/bootpath/spef/top_{case}.spef'
pnl=Path('/tmp/v9b-publish-main/projects/programmable_transceiver_platform/integration/macro/wired/pt_digital_macro.pnl.v')
cell='gf180mcu_fd_sc_mcu7t5v0__buf_1'
assert re.search(cell+r' output7767 \(\.I\(net9027\),\s*\.Z\(c_pll_cdr_en\),\s*\.VDD\(VDD\),\s*\.VNW\(VDD\),\s*\.VPW\(VSS\),\s*\.VSS\(VSS\)\);',pnl.read_text())
cmd=f"sed -n '/^.SUBCKT {cell} /,/^.ENDS/p' /foss/pdks/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/spice/*.spice"
buf=subprocess.check_output(['docker','run','--rm','--network','none','--memory=512m','--entrypoint','sh',info['image'],'-c',cmd],text=True)
assert buf.splitlines()[0].split()[2:]==['I','Z','VDD','VNW','VPW','VSS'] and len(buf.splitlines())==6
raw=spef.read_text()
assert '*C_UNIT 1 PF' in raw and '*R_UNIT 1 OHM' in raw
key,=re.findall(r'^(\*\d+) c_pll_cdr_en$',raw,re.M)
body=raw.split('*D_NET '+key+' ')[1].split('*END')[0]
head,rest=body.split('*CAP')
caps,res=rest.split('*RES')
names={}; parts=[buf,'XENBUF ensr enr_src vdd vdd 0 0 '+cell]
for row in head.splitlines():
    if not row.startswith('*I '):continue
    _,node,_,_,macro=row.split()
    name={'pt_pll_ring':'enr','pt_digital_macro':'enr_src','pt_core_bias_wired':'enr_bias','pt_antdiode':'enr_ant'+node.split(':')[0][1:]}[macro]
    names[node]=name
assert len(names)==5 and {'enr','enr_src','enr_bias'}<=set(names.values())
edges=[]
for row in res.strip().splitlines():
    i,a,b,v=row.split()
    for n in (a,b):
        if n not in names:
            assert n.startswith(key+':')
            names[n]='ern'+n.split(':')[1]
    parts.append(f'Reroute{i} {names[a]} {names[b]} {v}')
    edges.append((a,b))
reached={next(iter(names))}
while True:
    more={n for a,b in edges if a in reached or b in reached for n in (a,b)}-reached
    if not more:break
    reached.update(more)
assert reached==set(names)
total=coupled=internal=0
for row in caps.strip().splitlines():
    i,a,*other,v=row.split()
    if other:
        assert len(other)==1
        if a not in names:a,other[0]=other[0],a
        if other[0] in names:internal+=float(v)
        coupled+=float(v)
    target=names.get(other[0],'0') if other else '0'
    parts.append(f'Ceroute{i} {names[a]} {target} {v}p')
    total+=float(v)
assert abs(total-float(head.split()[0]))<1e-5
deck=out/'tb.cir'
s=deck.read_text()
old='VENR ensr 0 PWL(0 0 2n 0 2.1n 2.95)\nRENR ensr enr 100\nCENR enr 0 10f'
assert s.count(old)==1
s=s.replace(old,'VENR ensr 0 PWL(0 0 2n 0 2.1n 3.3)\n'+'\n'.join(parts))
s=re.sub(r'^(\.save .*|wrdata tran.txt .*)$',lambda m:m[1]+' v(enr_src) v(enr) v(enr_bias)',s,flags=re.M)
deck.write_text(s)
r=dict(case=case,base=sha(src/'startup.json'),deck=sha(deck),pnl=sha(pnl),spef=sha(spef),pF=total,coupled_pF=coupled,internal_pF=internal,resistors=len(edges))
(out/'inputs.json').write_text(json.dumps(r,indent=2))
c.f.ANALOG_IMAGE=info['image']
c.f.DOCKER_LIMITS=['--network','none','--cpus','1','--memory','6g','--memory-swap','6g','-e','OMP_NUM_THREADS=1']
c.f.ngspice(out,'tb.cir',timeout=14400)
d=np.loadtxt(out/'tran.txt')
t=d[:,0]
assert d.shape[1]==15 and np.isfinite(d).all() and np.all(np.diff(t)>0) and abs(t[-1]-45e-9)<1e-13
r['wave']=sha(out/'tran.txt')
for name,col,threshold in [('ph0',9,1.475),('ckp0',11,1.65),('source',12,1.65),('enable',13,1.65),('bias_enable',14,1.65)]:
    y=d[:,col]
    up=t[1:][(y[:-1]<=threshold)&(y[1:]>threshold)]
    r[name]=dict(edges_ns=(up*1e9).tolist(),swing_V=np.ptp(y[t>20e-9]),final_V=y[-1])
(out/'result.json').write_text(json.dumps(r,indent=2))
