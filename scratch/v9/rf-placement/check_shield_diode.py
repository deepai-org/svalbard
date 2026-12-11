"""Check the relocated diode and shield separation in the streamed RF chip."""
import argparse
import hashlib
import json
from pathlib import Path

import klayout.db as db

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('run', type=Path)
parser.add_argument('stream', type=Path)
args = parser.parse_args()
record = json.loads((args.run/'place.json').read_text())['antenna_diodes'][402]
assert record['net'] == 'c_lo_mmd_n[2]' and record['placed']
x, y = [round(v * 1000) for v in record['at']]
path = args.run / args.stream
layout = db.Layout()
layout.read(str(path))
assert layout.dbu == .001
top = layout.cell('pt_chip_top')
diodes = [inst for inst in top.each_inst() if inst.cell.name == 'pt_antdiode' and inst.trans.disp == db.Vector(x, y)]
assert len(diodes) == 1
box = diodes[0].bbox()
pdn = [inst for inst in top.each_inst() if inst.cell.name == 'pt_pdn']
assert len(pdn) == 1 and pdn[0].trans == db.Trans()
margin = 1000
window = box.enlarged(margin)
metal = {}
for name, number in [('Metal4', 46), ('Metal5', 81)]:
    shapes = db.Region(pdn[0].cell.begin_shapes_rec_overlapping(layout.layer(number, 0), window))
    metal[name] = dict(overlap_um2=(shapes & db.Region(box)).area()/1e6,
                       overlap_with_margin_um2=(shapes & db.Region(window)).area()/1e6)
print(json.dumps(dict(gds_sha256=hashlib.file_digest(path.open('rb'), 'sha256').hexdigest(),
                      diode_at_um=record['at'], margin_um=margin*.001, metal=metal), indent=2))
raise SystemExit(any(row['overlap_with_margin_um2'] for row in metal.values()))
