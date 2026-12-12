"""Compare each extracted terminal with the full DEF declaration and expected DC groups."""
from pathlib import Path
import copy
import gzip
import hashlib
import json
import re

here = Path(__file__).resolve().parent
root = here/'terminals'
def manifest(path):
    return {name:digest for digest,name in map(str.split,path.read_text().splitlines())}

def require(ok,reason):
    if not ok:
        raise ValueError(reason)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def read(name):
    return gzip.decompress((root/name).read_bytes())

eco = manifest(here.parents[4]/'projects/programmable_transceiver_platform/integration/signoff/eco/rf-ground-link.sha256')
raw = manifest(root/'routed-ports-input.sha256')
fixed = (root/'fixed_names.json').read_bytes()
route = read('routed.def.gz')
probes = read('probe-pins.json.gz')
require(digest(fixed)==eco['fixed_names.json'],'fixed routes')
require(digest(route)==raw['route/routed.def']==eco['route/routed.def'],'DEF')
require(raw['chip/pt_chip_top.gds']==eco['chip/pt_chip_top.gds'],'raw GDS')
require(digest(probes)==raw['probe-pins.json'],'probes')
names = set(json.loads(fixed))
ports = json.loads(probes)
require(len(names)==813 and names==ports.keys(),'net names')
nets = route.decode().split('\nNETS ')[1].split('END NETS')[0]
expected = {}
for name,pins in re.findall(r'^    - (\S+) ([^+;]+)\+ USE',nets,re.M):
    if name not in names:
        continue
    terms = re.findall(r'\( (\S+) (\S+) \)',pins)
    require(not re.sub(r'\( \S+ \S+ \)','',pins).strip(),'unparsed terminal')
    labels = ['.'.join(pair) for pair in terms]
    require(name not in expected and sorted(labels)==sorted(ports[name]),name)
    expected[name] = set(labels)
require(expected.keys()==names and sum(map(len,expected.values()))==2266,'coverage')

# These are DC groups, including the continuous conductors in the RF inductors.
groups = [set(x.split()) for x in ('LNA_SRC_P LNA_SRC_N LNA_TAIL',
          'LNA_TANK_P LNA_TANK_N LNA_VTK','LOI_IP LOI_IN','LOI_QP LOI_QN')]
for rail,count in [('VDD',102),('VSS',257)]:
    hooks = {n for n in names if re.fullmatch(rail+r'__HK\d+',n)}
    require(len(hooks)==count,rail)
    groups.append(hooks)
def partitions(rows):
    require(rows.keys()==names,'net names')
    found = {}
    for name,row in rows.items():
        require(row['pins'].keys()==expected[name],'terminal names')
        hits = list(row['pins'].values())
        require(all(len(x)==1 and x[0][0]=='pt_chip_top' for x in hits),'ambiguous terminal')
        require(all(x==hits[0] for x in hits) and hits[0]==row['common'] and row['connected'],'open')
        found.setdefault(tuple(hits[0][0]),set()).add(name)
    require({frozenset(g) for g in found.values() if len(g)>1}==set(map(frozenset,groups)),'DC groups')
    return len(found)

def controls(rows):
    for reason in ('terminal names','ambiguous terminal','open','DC groups'):
        altered = copy.deepcopy(rows)
        row = altered['HOST_CLK']
        pin = next(iter(row['pins']))
        other = altered['WIRE_CK']['common']
        if reason=='terminal names':
            del row['pins'][pin]
        elif reason=='ambiguous terminal':
            row['pins'][pin].extend(other)
        elif reason=='open':
            row['pins'][pin]=other
        else:
            row['common']=other
            row['pins']=dict.fromkeys(row['pins'],other)
        try:
            partitions(altered)
        except ValueError as error:
            require(str(error)==reason,'unexpected rejection')
        else:
            raise ValueError('missed '+reason)

release = manifest(here/'release/filled-lo-input.sha256')['fill/analog_filled.gds']
for stage,sha in [('raw',raw['chip/pt_chip_top.gds']),('preview',eco['fill/analog_filled.gds']),('release',release)]:
    data = read(stage+'.json.gz')
    if stage!='raw':
        inputs = manifest(root/(stage+'.sha256'))
        require(inputs['fill/analog_filled.gds']==sha and inputs['probe-pins.json']==digest(probes)
                and inputs['pin-probes.json']==digest(read('raw.json.gz')),'stream binding')
    rows = json.loads(data)
    checkpoint = json.loads(read(stage+'.checkpoint.gz'))
    gds = '/run/chip/pt_chip_top.gds' if stage=='raw' else '/run/fill/analog_filled.gds'
    require(checkpoint['inputs']=={gds:sha,'/run/probe-pins.json':digest(probes),
            '/scripts/extract.py':digest((root/'extract.py').read_bytes())},'extraction inputs')
    require(len(checkpoint['report'])==800 and
            all(rows[name]==item for name,item in checkpoint['report'].items()),'checkpoint disagreement')
    count = partitions(rows)
    controls(rows)
    print(stage,sha[:8],count,'DC groups, 2266 terminals, four controls detected')

preview_hashes = {'early-filled-check/pin-probes.json':digest(read('preview.json.gz')),
                  'early-filled-check/pin-probes.json.checkpoint':digest(read('preview.checkpoint.gz'))}
require(manifest(root/'preview-extraction.sha256')==preview_hashes,'preview extraction manifest')
