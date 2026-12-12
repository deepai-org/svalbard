"""Compare the five spacing-ECO supply reports against the prior audited joints."""
from pathlib import Path
import hashlib
import json
import sys

if not __debug__:
    raise RuntimeError('Assertions required')
here = Path(__file__).resolve().parent
prior = here.parents[2]/'cross-verification/rf-hook-IR/results'
root = Path(sys.argv[1]) if len(sys.argv)>1 else here/'supply'

def read(name, parent=root):
    return json.loads((parent/name).read_text())

def manifest(path):
    return {name:h for h,name in map(str.split,path.read_text().splitlines())}

def report(mode, parent=root):
    return read('k2_rf_'+mode+'.json',parent)

eco = manifest(here.parents[4]/'projects/programmable_transceiver_platform/integration/signoff/eco/rf-ground-link.sha256')
assert manifest(root/'inputs.sha256')['chip/pt_chip_top.gds'] == eco['chip/pt_chip_top.gds']
real, broken, shorted = map(report,('real','break','short'))
assert real['result']=='PASS' and not real['fails'] and len(real['warn'])==173
assert real['warn']==report('real',prior)['warn']
rails = real['supply_net_id']
assert set(rails)==set(report('real',prior)['supply_net_id'])
assert len(set(map(tuple,rails.values())))==len(rails)==8
assert broken['result']==shorted['result']=='FAIL'
assert broken['neg']=='break' and broken['seed']['net']=='VDD__HK0'
assert len(broken['fails'])==2 and all(x.startswith('CONT ') for x in broken['fails'])
assert any('por.vdd3v3' in x for x in broken['fails'])
assert shorted['neg']=='short' and shorted['seed']['rail']=='RAIL_pll'
assert shorted['seed']['vdd_pin']==['por','vdd3v3']
assert any(x.startswith('SHORT ') and 'RAIL_pll' in x and 'VDD' in x for x in shorted['fails'])
print('Eight distinct supply nets and both connectivity controls verified')
def joints(data):
    by_pin={r['pin']:r for r in data['rows']}
    assert len(by_pin)==len(data['rows'])==data['pins']==497
    return by_pin

ir=report('ir')
assert ir['result']=='PASS' and not ir['fails']
loads=read('heavy_rf.json')
assert loads==read('heavy_rf.json',prior) and len(loads)==33
pins=joints(ir)
assert sum(v["status"]=="NOINST" for v in pins.values())==166 and all(("mA" in v)==(v["status"]!="NOINST") for v in pins.values())
assert {n:v['mA'] for n,v in pins.items() if v.get('mA',0)>0}==loads
old=joints(report('ir',prior))
changes={n for n in pins if pins[n]!=old[n]}
expected={'digital.wire_rx_edge[11]':('VSS__HK195',.12,12.9),
          'digital.rf_rx_sample[12]':('VSS__HK206',.13,13.2)}
assert pins.keys()==old.keys() and changes==set(expected), sorted(changes)
for pin,(hook,area,cap) in expected.items():
    assert hook in read('changes.json',here.parent)
    assert old[pin]['mA']==0 and old[pin]['net']=='VSS' and old[pin]['status']=='ok'
    assert old[pin]['direct_um2']==.11 and old[pin]['joint_cap_mA']==12.4
    assert pins[pin]==dict(old[pin],direct_um2=area,joint_cap_mA=cap)
assert all(pins[n]['status'] in ('ok','plate') and pins[n]['joint_cap_mA']>=load and pins[n].get('joint_drop_mV',0)<=10 for n,load in loads.items())
print('495 records unchanged including all 33 loaded pins. Two unloaded VSS overlaps increased.')
control=report('onecut')
assert control['result']=='FAIL' and len(control['fails'])==1
seed=joints(control)
assert seed.keys()==pins.keys()
bad,=[n for n in pins if seed[n]!=pins[n]]
assert bad in loads and seed[bad]['status']=='OVER' and seed[bad]['neg']
assert seed[bad]['joint_cuts']==1 and seed[bad]['direct_um2']==0
print('Overload detected at',bad)
hashes=manifest(root.parent/'k2-ok.sha256')
for name,digest in hashes.items():
    path=root.parent/'k2-source.sha256' if name=='killers/k2-source.sha256' else root/Path(name).name
    assert hashlib.sha256(path.read_bytes()).hexdigest()==digest, name
assert set(hashes)=={'killers/k2-source.sha256'}|{'killers/supply/'+n for n in
    ['inputs.sha256','completion.exit','heavy_rf.json']+['k2_rf_'+m+'.json' for m in ('real','break','short','ir','onecut')]}
assert (root/'completion.exit').read_text().strip()=='0'
