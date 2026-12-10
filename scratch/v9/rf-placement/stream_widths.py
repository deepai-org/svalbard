"""Check the modeled width along each complete Manhattan DEF segment in the streamed routing cell."""
import argparse
import collections
import json
from pathlib import Path
import sys

import klayout.db as db

assembly = Path(__file__).resolve().parents[3] / 'projects/programmable_transceiver_platform/integration/assembly'
sys.path.insert(0, str(assembly))
from route_rc_gate import parse_def

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('gds', type=Path)
p.add_argument('routed_def', type=Path)
p.add_argument('nets', nargs='+')
a = p.parse_args()
layout = db.Layout()
layout.read(str(a.gds))
cell = layout.cell('pt_top_wiring')
top = layout.cell('pt_chip_top')
if cell is None or top is None or not any(i.cell_index == cell.cell_index() and i.cplx_trans == db.ICplxTrans() for i in top.each_inst()):
    raise ValueError('expected routing cell at top level with identity transform')
_, routes = parse_def(a.routed_def, set(a.nets))
layers = dict(zip(('Metal1','Metal2','Metal3','Metal4','Metal5'), (34,36,42,46,81)))
report = {}
for net in a.nets:
    required = collections.defaultdict(db.Region)
    segments = routes[net]['segs']
    if not segments:
        raise ValueError(f'{net} has no modeled wire segments')
    for layer, (x,y), (u,v), width in segments:
        if x == u and y == v:
            continue
        half = width * 500
        if y == v:
            coords = [min(x,u), y-half, max(x,u), y+half]
        elif x == u:
            coords = [x-half, min(y,v), x+half, max(y,v)]
        else:
            raise ValueError(f'diagonal segment on {net}')
        required[layer].insert(db.Box(*(round(t/(1000*layout.dbu)) for t in coords)))
    result = {}
    for layer, region in required.items():
        li = layout.find_layer(layers[layer], 0)
        if li is None: raise ValueError(f'missing GDS layer {layer}')
        window = region.bbox()
        material = db.Region(db.RecursiveShapeIterator(layout, cell, li, window, True))
        gaps = region - material
        result[layer] = dict(missing_um2=round(gaps.area()*layout.dbu**2, 8), missing_regions=gaps.count())
        if not gaps.is_empty():
            result[layer]['first_missing_bbox_um'] = str(next(gaps.each()).bbox().to_dtype(layout.dbu))
    report[net] = dict(segment_count=len(segments), layers=result)
print(json.dumps(report, indent=2))
sys.exit(any(l['missing_regions'] for n in report.values() for l in n['layers'].values()))
