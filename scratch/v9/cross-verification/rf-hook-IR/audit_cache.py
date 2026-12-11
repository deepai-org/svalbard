"""Validate current measurements against an extraction without net reuse."""
from pathlib import Path
import ast,json,sys
def read(p):return json.loads(Path(p).read_text())
def rows(p,count):
    r=read(p)
    result={x['pin']:x for x in r['rows']}
    assert len(result)==len(r['rows'])==r['pins']==count
    return result
out=Path(sys.argv[1])
base=rows('k2_rf_ir.json',497)
fresh=rows(out/'k2_rf_ir.json',497)
control=rows('uncached/results/k2_rf_ir.json',34)
loads=read('heavy_rf.json')
assert loads==read('uncached/results/heavy_rf.json')==read(out/'heavy_rf.json')
edge='atb1_leaf17.VSS'
assert len(loads)==33 and set(control)==set(loads)|{edge}
assert set(fresh)==set(base)
assert read(out/'k2_rf_ir.json')['result']==read('uncached/results/k2_rf_ir.json')['result']=='PASS'
assert all(fresh[n]==r for n,r in control.items())
for n,current in loads.items():
    r=fresh[n]
    assert r['mA']==current and r['joint_cap_mA']>=current and r['status'] in ('ok','plate')
    assert r.get('joint_drop_mV',0)<=10
assert base[edge]['status']=='NO JOINT' and fresh[edge]==dict(base[edge],status='edge',shared_edge_um=0.28)
assert fresh[edge]['joint_cap_mA']==fresh[edge]['mA']==0
aliases={'isw_pll.VDD':'isw_debug.VDD','isw_rf_tx.VDD':'isw_lod.VDD','isw_rf_tx_b.VDD':'isw_lod.VDD'}
assert {n for n in base if base[n]!=fresh[n]}==set(aliases)|{edge}
pieces={}
for line in Path('uncached/results/k2_rf_ir.log').read_text().splitlines():
    if not line.startswith('PIECE '):continue
    _,i,p,rest=line.split(maxsplit=3)
    cid,c,d,e=rest.rsplit(maxsplit=3)
    pieces.setdefault(i+'.'+p,[]).append((ast.literal_eval(cid),int(c),float(d),float(e)))
summary={}
for pin,earlier in aliases.items():
    x,=pieces[pin]
    y,=pieces[earlier]
    assert x[0][:2]==y[0][:2] and x[0][2]!=y[0][2]
    assert list(base).index(earlier)<list(base).index(pin)
    assert fresh[pin]['joint_cuts']==x[1]<y[1]==base[pin]['joint_cuts']
    assert fresh[pin]['direct_um2']==round(x[2],2)<round(y[2],2)==base[pin]['direct_um2']
    assert fresh[pin]['joint_cap_mA']<base[pin]['joint_cap_mA']
    summary[pin]=dict(previous_source=earlier,old=base[pin],new=fresh[pin],pieces=[x,y])
report=dict(unchanged=493,heavy_checked=len(loads),shared=fresh[edge],cache_collisions=summary)
if len(sys.argv)>2:
    neg=rows(out/'k2_rf_onecut.json',497)
    bad,=[k for k in fresh if fresh[k]!=neg[k]]
    assert bad in loads and neg[bad]['neg'] and neg[bad]['status']=='OVER' and neg[bad]['joint_cuts']==1 and neg[bad]['direct_um2']==0
    assert read(out/'k2_rf_onecut.json')['result']=='FAIL' and len(read(out/'k2_rf_onecut.json')['fails'])==1
    report['negative']=neg[bad]
print(json.dumps(report,indent=2))
