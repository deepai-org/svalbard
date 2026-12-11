"""Measure minimum planar clearance from the LO keepout to RF macro bounds."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import klayout.db as db
from lo_fill_region import lo_fill_region

parser = argparse.ArgumentParser(description=__doc__)
for name in ('gds', 'manifest', 'tracks', 'fanout', 'ribbon'):
    parser.add_argument(name, type=Path)
args = parser.parse_args()
layout = db.Layout()
layout.read(str(args.gds))
top = layout.cell('pt_chip_top')
if layout.dbu != .001 or top is None:
    raise ValueError('unexpected stream')
with args.gds.open('rb') as f:
    digest = hashlib.file_digest(f, 'sha256').hexdigest()
ribbon = json.loads(args.ribbon.read_text())
keep = lo_fill_region(json.loads(args.tracks.read_text()), args.fanout)
if (ribbon['gds_sha256'] != digest or keep.area() != round(ribbon['area_um2'] * 1e6)
        or ribbon['missing_um2'] or any(d['overlap_um2'] for d in ribbon['dummy'].values())):
    raise ValueError('inconsistent ribbon evidence')
rects = []
for poly in keep.each():
    for tile in poly.decompose_trapezoids():
        if not tile.is_box():
            raise ValueError('non-rectilinear LO region')
        rects.append(tile.bbox())

def distance(a, b):
    dx = max(0, a.left - b.right, b.left - a.right)
    dy = max(0, a.bottom - b.top, b.bottom - a.top)
    return math.hypot(dx, dy) * layout.dbu

def measure(box):
    nearest = min(rects, key=lambda r: distance(r, box))
    return dict(bounds_nm=str(box), nearest_keepout_nm=str(nearest),
                clearance_um=distance(nearest, box))

manifest = {m['name']: m for m in json.loads(args.manifest.read_text())['instances']}
rows = {}
for name in ('lna', 'lna_deg_n', 'lna_deg_p', 'lna_ind_n', 'lna_ind_p',
             'pad_rf_rx', 'pad_rf_tx', 'qvco'):
    m = manifest[name]
    inst, = [i for i in top.each_inst() if i.cell.name == m['cell'] and str(i.trans) == m['trans']]
    rows[name] = measure(inst.bbox())
    if name == 'qvco':
        spirals = [i for i in inst.cell.each_inst() if i.cell.name.startswith('pt_spiral_ind')]
        if len(spirals) != 2:
            raise ValueError('expected two QVCO spirals')
        for index, spiral in enumerate(spirals):
            rows[f'qvco_spiral_{index}'] = measure(spiral.bbox().transformed(inst.trans))
minimum = min(row['clearance_um'] for row in rows.values())
print(json.dumps(dict(gds_sha256=digest, keepout_area_um2=keep.area()/1e6,
                      minimum_um=minimum, meets_200um=minimum >= 200, targets=rows), indent=2))
