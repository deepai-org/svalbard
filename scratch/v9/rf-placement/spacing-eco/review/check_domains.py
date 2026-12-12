"""Replay extracted supply aliases, provider bindings and the two K2 warning classes."""
from pathlib import Path
from copy import deepcopy
import gzip
import hashlib
import json
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[2]/'cross-verification'))
from check_rf_supply import require, smoke, audit

folder = here/'terminals'
record = json.loads((folder/'supply-review.json').read_text())
files = {'nets.json':'terminals/nets.json','killers/supply/k2_rf_real.json':'supply/k2_rf_real.json',
         'layout-smoke/extract/layout.spice':'terminals/layout.spice',
         'pin-probes.json':'terminals/raw.json.gz',
         'release-stream/early-filled-check/pin-probes.json':'terminals/release.json.gz',
         'probe-pins.json':'terminals/probe-pins.json.gz',
         'killers/binding/connectivity.json':'terminals/connectivity.json.gz',
         'killers/binding/k1-none.json':'killers/binding/k1-none.json',
         'layout-smoke/summary.json':'layout-smoke/summary.json'}
def data(name):
    path = here/files[name]
    content = path.read_bytes()
    if path.suffix=='.gz':
        content = gzip.decompress(content)
    require(hashlib.sha256(content).hexdigest()==record['hashes'][name],name)
    return content

def load(name):
    return json.loads(data(name))

for key in files:
    data(key)
layout = smoke(data('layout-smoke/extract/layout.spice').decode())
report = load('killers/supply/k2_rf_real.json')
pins = load('killers/binding/connectivity.json')['pin_to_net']
raw = record['hashes']['chip/pt_chip_top.gds']
filled = record['hashes']['release-stream/fill/analog_filled.gds']
require(raw==load('layout-smoke/summary.json')['gds_sha256']==load('killers/binding/k1-none.json')['gds_sha256'],'raw')
require(filled==(here/'release/filled-lo-input.sha256').read_text().split()[0],'release')
domains = {}
for warning in report['warn']:
    if warning.startswith('UNVERIFIED hook '):
        pin = warning.split()[-2]
        domain = warning.split()[-3].split('__')[0]
        node = pins[pin]['layout_net']
        require(node and domains.setdefault(domain,node)==node and
                pins[pin]['expected_ref_nets']==[domain] and layout[pin]==domain,pin)
require(set(domains)=={'VSS','VDD'} and len(set(domains.values()))==2,'binding')
for name,path in [('raw','pin-probes.json'),('filled','release-stream/early-filled-check/pin-probes.json')]:
    result = audit(load('nets.json'),report,load(path),layout)
    expected = record['results'][name].copy()
    controls = expected.pop('controls')
    require(set(controls)=={'hook','diode','short','smoke','switch','missing'},'control set')
    require(result==expected,name)
    print(name,result['terminal_groups'],'probed groups,',sum(result['warnings'].values()),'warnings accounted for')
    probes = load(path)
    nets = load('nets.json')
    for fault in ('hook','diode','short','smoke','switch','missing'):
        bad = deepcopy(probes)
        other = layout.copy()
        if fault=='hook':
            bad['VSS__HK316']['pins']['io_bidir_39.CS']=bad['RAIL_pll']['common']
        elif fault=='diode':
            del bad['RAIL_pll']['pins']['antd_91.A']
        elif fault=='short':
            for key in ('common','pins'):
                if key=='common':
                    bad['RAIL_pll'][key]=bad['RAIL_debug'][key]
                else:
                    bad['RAIL_pll'][key]=dict.fromkeys(bad['RAIL_pll'][key],bad['RAIL_debug']['common'])
        elif fault=='switch':
            other['isw_rf_rx.VISL']='VDD'
        elif fault=='smoke':
            other['io_bidir_39.CS']='VDD'
        else:
            del other['txmix_q.VSS']
        try:
            audit(nets,report,bad,other)
        except ValueError as error:
            require(str(error)==controls[fault],fault)
        else:
            raise ValueError('accepted '+fault)
