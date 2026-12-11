"""Seed unchanged v8 signal routes outside all changed placement and protected routing geometry."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys

import klayout.db as db

parser = argparse.ArgumentParser(description=__doc__)
for key in ('baseline', 'candidate', 'candidate_gds', 'output'):
    parser.add_argument(key, type=Path)
parser.add_argument('--rule-reference', type=Path,
                    help='global-route DEF from the same rule setup for validating imported NDR declarations')
parser.add_argument('--layer-aware', action='store_true',
                    help='Check routes against each changed instance on its actual conductor layers')
parser.add_argument('--donor-drc', type=Path,
                    help='Exclude donor nets named in the final detailed-route marker report')
args = parser.parse_args()
marked = set()
if args.donor_drc:
    report = args.donor_drc.read_text()
    markers = report.split('violation type:')
    if markers[0].strip():
        raise ValueError('Unexpected text before the first detailed-route marker')
    for marker in markers[1:]:
        sources = re.search(r'(?m)^\s*srcs: (.+)$', marker)
        if sources is None:
            raise ValueError('Detailed-route marker has no source record')
        names = re.findall(r'\bnet:(\S+)', sources[1])
        if not names:
            raise ValueError('Detailed-route marker cannot be attributed to a net')
        marked.update(names)
args.output.mkdir(exist_ok=False)
assembly = Path(__file__).resolve().parents[3] / 'projects/programmable_transceiver_platform/integration/assembly'
sys.path.insert(0, str(assembly))
from route_rc_gate import parse_def, parse_lef, pin_rects

metals = (34, 36, 42, 46, 81)
cuts = (35, 38, 40, 41)
halo = 1200
layers = (*metals, *cuts, 37, 75)

def load_layout(path):
    layout = db.Layout()
    layout.read(str(path))
    if layout.dbu != .001:
        raise ValueError(f'Unexpected units in {path}')
    return layout

def regions(layout, cell, layer):
    idx = layout.find_layer(layer, 0)
    return db.Region() if idx is None else db.Region(cell.begin_shapes_rec(idx))

def group_instances(layout):
    top = layout.cell('pt_chip_top')
    if any(not top.shapes(i).is_empty() for i in layout.layer_indexes()):
        raise ValueError('Unexpected direct top-level geometry in placement')
    groups = defaultdict(dict)
    for inst in top.each_inst():
        # Cell indices can differ between layouts. Name and transform describe the placement.
        if inst.is_regular_array():
            key = (str(inst.cplx_trans), str(inst.a), str(inst.b), inst.na, inst.nb)
        else:
            key = (str(inst.cplx_trans),)
        if key in groups[inst.cell.name]:
            raise ValueError('Duplicate instance of a master with the same transform')
        groups[inst.cell.name][key] = inst
    return groups

old = load_layout(args.baseline/'placed.gds')
new = load_layout(args.candidate/'placed.gds')
old_instances, new_instances = map(group_instances, (old, new))
context = {layer:db.Region() for layer in layers}
moved = db.Region()
changes = {}
grids = {'pt_pdn', 'pt_direct_land', 'pt_island_bar', 'retained_provider_ring'}
for name in sorted(old_instances.keys() | new_instances.keys()):
    left, right = old_instances.get(name, {}), new_instances.get(name, {})
    if name in grids:
        identity = {('r0 *1 0,0',)}
        if set(left) != identity or set(right) != identity:
            raise ValueError(f'Unexpected transform of {name}: {list(left)}, {list(right)}')
        for layer in layers:
            delta = regions(old, old.cell(name), layer) ^ regions(new, new.cell(name), layer)
            context[layer] += delta
        continue
    same = set(left) & set(right)
    diff = db.LayoutDiff()
    identical = bool(same) and diff.compare(old.cell(name), new.cell(name), diff.Silent | diff.SmartCellMapping | diff.NoProperties, 0)
    old_lef = args.baseline/'lef'/(name+'.lef')
    new_lef = args.candidate/'lef'/(name+'.lef')
    if old_lef.exists() != new_lef.exists() or (old_lef.exists() and old_lef.read_bytes() != new_lef.read_bytes()):
        identical = False
    if not identical:
        same.clear()
    changed = [(layout, inst) for layout,table in ((old,left),(new,right))
               for key,inst in table.items() if key not in same]
    for layout,inst in changed:
        if not args.layer_aware or inst.is_regular_array():
            moved.insert(inst.bbox())
            continue
        # Keep both footprints, including geometry shared by different nets at the two placements.
        for layer in layers:
            context[layer] += regions(layout,inst.cell,layer).transformed(inst.cplx_trans)
    if changed:
        changes[name] = len(changed)

def obstructions(run):
    by_layer = {n: db.Region() for n in metals}
    text = (run/'design.def').read_text()
    part = text.split('\nBLOCKAGES ',1)[1].split('END BLOCKAGES',1)[0]
    blocks = re.findall(r'- LAYER Metal([1-5]) RECT \( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \) ;',part)
    if len(blocks) != int(part.split()[0]):
        raise ValueError('Unsupported DEF blockage geometry')
    for layer,x1,y1,x2,y2 in blocks:
        by_layer[metals[int(layer)-1]].insert(db.Box(*map(int,(x1,y1,x2,y2))))
    obs = (run/'lef/pt_pdn.lef').read_text().split('\n  OBS\n',1)[1].split('\n  END',1)[0]
    layer = None
    for line in obs.splitlines():
        words = line.replace(';',' ').split()
        if not words:continue
        if words[0]=='LAYER':
            layer = metals[int(words[1][-1])-1] if re.fullmatch(r'Metal[1-5]',words[1]) else None
        elif words[0]=='RECT' and layer is not None:
            by_layer[layer].insert(db.Box(*(round(float(v)*1000) for v in words[1:])))
        elif words[0]!='RECT':
            raise ValueError('Unsupported PDN abstract obstruction')
    return by_layer

old_obs,new_obs=map(obstructions,(args.baseline,args.candidate))
for layer in metals:
    context[layer] += new_obs[layer] - old_obs[layer]
fixed_layout = load_layout(args.candidate_gds)
fixed_cell = fixed_layout.cell('pt_top_wiring')
if fixed_cell is None:
    raise ValueError('No drawn routes in candidate stream')
for layer in (*metals, *cuts):
    context[layer] += regions(fixed_layout, fixed_cell, layer)
moved = moved.merged()
blocked = {}
for i,layer in enumerate(metals):
    block = context[layer] + context[37] + moved
    if i >= 3:
        block += context[75].sized(2300)
    for j in (i-1, i):
        if 0 <= j < len(cuts):
            block += context[cuts[j]]
    blocked[layer] = block.merged().sized(halo)

baseline_def = args.baseline/'route/routed.def'
candidate_def = args.candidate/'design.def'
def sections(path):
    parts = re.split(r'(?m)^(NETS \d+ ;\s*$|END NETS\s*$)', path.read_text())
    if len(parts) != 5:
        raise ValueError(f'Invalid NETS section in {path}')
    return parts
def net_records(section):
    return {m[1]:m[2] for m in re.finditer(r'(?m)^\s*- (\S+)\s+([^;]*);', section)}
before, after = sections(baseline_def), sections(candidate_def)
old_text, new_text = net_records(before[2]), net_records(after[2])
old_comp, old_nets = parse_def(baseline_def, set(old_text))
new_comp, new_nets = parse_def(candidate_def, set(new_text))
old_lef = parse_lef(sorted((args.baseline/'lef').glob('*.lef')))
new_lef = parse_lef(sorted((args.candidate/'lef').glob('*.lef')))
def rules(header):
    section = header.split('\nNONDEFAULTRULES ',1)[1].split('\nEND NONDEFAULTRULES',1)[0]
    return {m[1]:m[0].strip() for m in re.finditer(r'(?m)^\s*- (\S+)\s+[^;]*;', section)}
available = rules(after[0])
signed_rules = rules(before[0])
current_rules = rules(sections(args.rule_reference or args.candidate/'route/groute.def')[0])
importable = {name:entry for name,entry in current_rules.items()
              if name in signed_rules and entry.split() == signed_rules[name].split()}
added_rules = set()
def hook_signatures(run):
    hooks = json.loads((run/'place.json').read_text())['hooks']
    return {h['net']:(h['net'].split('__HK')[0],h['inst'],h['pin'],h['layer'],tuple(h['piece'])) for h in hooks}
old_hooks,new_hooks=map(hook_signatures,(args.baseline,args.candidate))
by_signature={v:k for k,v in old_hooks.items()}
if len(by_signature)!=len(old_hooks):raise ValueError('ambiguous baseline power hooks')
def terminal_keys(net,comp,lef,hook):
    result=[]
    for inst,pin in net['conn']:
        master=comp[inst][0]
        name='physical-'+master if master in ('pt_antdiode','pt_antdiode_s') else inst
        port='physical-hook' if hook and inst=='pdn' and re.fullmatch(r'HK\d+',pin) else pin
        result.append((name,port,tuple(sorted(tuple(r) for r in pin_rects(comp,lef,inst,pin)))))
    return sorted(result)
# Read exactly the physical via pads and cut extensions used by the signed DEF.
opts = db.LoadLayoutOptions()
cfg = opts.lefdef_config
cfg.map_file='/pdk/gf180mcuD/libs.tech/klayout/tech/gf180mcu.map'
cfg.read_lef_with_def=False
cfg.lef_files=['/pdk/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/techlef/gf180mcu_fd_sc_mcu7t5v0__nom.tlef',
               str(assembly/'hookmc_vias.lef'), *map(str,sorted((args.baseline/'lef').glob('*.lef')))]
cfg.produce_net_names=True
cfg.net_property_name='net'
cfg.produce_cell_outlines=False
cfg.produce_regions=False
cfg.produce_blockages=False
cfg.produce_obstructions=False
cfg.produce_labels=False
wires = db.Layout()
wires.read(str(baseline_def),opts)
if wires.dbu != .001:
    raise ValueError('Unexpected signed DEF units')
model=defaultdict(lambda:defaultdict(db.Region))
for layer in metals:
    for shape in wires.top_cell().shapes(wires.layer(layer,0)).each():
        name=shape.property('net')
        if name is None:raise ValueError('Missing DEF net property')
        model[name][layer].insert(shape.polygon)
via_shapes={}
for name,net in old_nets.items():
    for _,(x,y),_,via in net['vias']:
        if via not in via_shapes:
            cell=wires.cell('VIA_'+via)
            if cell is None:raise ValueError('Missing via '+via)
            via_shapes[via]={layer:regions(wires,cell,layer) for layer in metals}
        for layer,wire in via_shapes[via].items():
            if not wire.is_empty():model[name][layer].insert(wire.moved(x,y))

reasons = {}
inherited = {}
sources = {}
route_pattern=re.compile(r'\+ (?:ROUTED|FIXED)\b.*',re.S)
for name,body in new_text.items():
    if route_pattern.search(body):reasons[name]='already drawn';continue
    old_name = by_signature.get(new_hooks[name]) if name in new_hooks else name
    if old_name not in old_nets or old_name not in model:
        reasons[name]='no equivalent baseline route';continue
    if old_name in marked:
        reasons[name]='donor DRC marker';continue
    old_net,new_net=old_nets[old_name],new_nets[name]
    if terminal_keys(old_net,old_comp,old_lef,old_name in old_hooks)!=terminal_keys(new_net,new_comp,new_lef,name in new_hooks):
        reasons[name]='changed terminals or pin metal';continue
    if any(not (metal&blocked[layer]).is_empty() for layer,metal in model[old_name].items()):
        reasons[name]='near changed geometry';continue
    old_rule=re.search(r'\+ NONDEFAULTRULE (\S+)',old_text[old_name])
    if old_rule and old_rule[1] not in available and old_rule[1] not in importable:
        reasons[name]='incompatible NDR';continue
    route=route_pattern.search(old_text[old_name])
    if not route:reasons[name]='no baseline geometry';continue
    if old_rule and old_rule[1] not in available:added_rules.add(old_rule[1])
    ndr=' + NONDEFAULTRULE '+old_rule[1] if old_rule else ''
    inherited[name]=body.rstrip()+ndr+'\n      '+route[0].replace('+ ROUTED','+ FIXED')
    reasons[name]='seeded' if old_name==name else 'seeded equivalent hook'
    sources[name]=old_name

def replace(match):
    name=match[1]
    return '- '+name+' '+inherited[name]+' ;' if name in inherited else match[0]
after[2]=re.sub(r'(?m)^[ \t]*- (\S+)\s+[^;]*;',replace,after[2])
if added_rules:
    after[0]=re.sub(r'(?m)^NONDEFAULTRULES (\d+) ;',lambda m:f'NONDEFAULTRULES {int(m[1])+len(added_rules)} ;',after[0],count=1)
    after[0]=after[0].replace('\nEND NONDEFAULTRULES','\n'+'\n'.join(importable[n] for n in sorted(added_rules))+'\nEND NONDEFAULTRULES',1)
(args.output/'sources.json').write_text(json.dumps(sources,indent=2))
(args.output/'design.def').write_text(''.join(after))
(args.output/'decisions.json').write_text(json.dumps(reasons,indent=2))
(args.output/'summary.json').write_text(json.dumps({'counts':dict(Counter(reasons.values())), 'changed_master_boxes':changes,
                                                     'clearance_um':halo*.001},indent=2))
