"""Trace strap-only paths through released M4, Via4 and M5 polygons between macro pin rectangles."""
import argparse
import json
from pathlib import Path

import klayout.db as db

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('run', type=Path)
p.add_argument('gds', type=Path)
p.add_argument('--extract-dir', type=Path, help='write traced polygons and terminal metal for sheet resistance modeling')
args = p.parse_args()
r = args.run
place = json.loads((r/'place.json').read_text())
masters = json.loads((r/'masters.json').read_text())
instances = {**json.loads((r/'pads.json').read_text())['pads'], **place['blocks']}
layout = db.Layout()
layout.read(str(args.gds))
unit = layout.dbu
top = layout.cell('pt_chip_top')
cell = layout.cell('pt_island_bar')
if not any(i.cell_index == cell.cell_index() and i.cplx_trans == db.ICplxTrans() for i in top.each_inst()):
    raise ValueError('missing identity-transformed bar cell')
layers = {'Metal4': 46, 'Metal5': 81}
metal = {k: db.Region(cell.begin_shapes_rec(layout.layer(v, 0))).merged() for k, v in layers.items()}
cuts = db.Region(cell.begin_shapes_rec(layout.layer(41, 0))).merged()


def terminal(endpoint):
    name, pin = endpoint
    inst = instances[name]
    master = masters[inst['master']]
    origin = master['origin']
    transform = db.Trans.from_s(inst['trans'])
    result = {k: db.Region() for k in layers}
    for layer, rect in master['pins'][pin]:
        if layer in layers:
            local = db.Box(*(round((x + origin[i % 2])/unit) for i, x in enumerate(rect)))
            result[layer].insert(transform * local)
    return result


report = {}
for strap in place['routed_straps']:
    name = strap['net']
    if name not in place['strap_only_nets'] or 'skipped' in strap:
        continue
    source = terminal(strap['a'])
    sink = terminal(strap['b'])
    planes = {k: (metal[k] + source[k] + sink[k]).merged() for k in layers}
    active = {k: planes[k].interacting(source[k]) for k in layers}
    valid = cuts.inside(planes['Metal4']).inside(planes['Metal5'])
    while True:
        through = valid.inside(active['Metal4']) + valid.inside(active['Metal5'])
        new = {k: (active[k] + planes[k].interacting(through)).merged() for k in layers}
        if all((new[k]-active[k]).is_empty() for k in layers):
            break
        active = new
    complete_cuts = cuts.inside(active['Metal4']).inside(active['Metal5']).count()
    reached = any(not (active[k] & sink[k]).is_empty() for k in layers)
    if args.extract_dir:
        args.extract_dir.mkdir(exist_ok=True, parents=True)
        def rectangles(region):
            rects = []
            for t in region.merged().decompose_trapezoids_to_region().each():
                box = t.bbox()
                if t.area() != box.area():
                    raise ValueError(f'non-Manhattan trapezoid in {name}')
                rects.append([v*unit for v in (box.left, box.bottom, box.right, box.top)])
            return rects
        geometry = {k: dict(conductor=rectangles(active[k]), source=rectangles(source[k]),
                            sink=rectangles(sink[k])) for k in layers}
        geometry['via4_centers'] = [[c.bbox().center().x*unit,c.bbox().center().y*unit]
                                    for c in valid.inside(active['Metal4']).inside(active['Metal5']).each()]
        (args.extract_dir/(name+'.json')).write_text(json.dumps(geometry))
    report[name] = dict(source=strap['a'], sink=strap['b'], reached=reached,
                        via4_in_component=complete_cuts, placement_via4=strap['via4'],
                        metal_area_um2={k: round((active[k] & metal[k]).area()*unit**2,3) for k in layers})
if set(report) != set(place['strap_only_nets']):
    raise ValueError('incomplete strap coverage')
print(json.dumps(report, indent=2))
raise SystemExit(any(not v['reached'] or v['via4_in_component'] != v['placement_via4'] for v in report.values()))
