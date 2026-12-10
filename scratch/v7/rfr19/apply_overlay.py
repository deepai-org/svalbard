"""Apply the RFR-19 trial overlay to the frozen v6 LNA. Requires klayout.db."""
import argparse
import hashlib
from pathlib import Path

import klayout.db as db

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('base', type=Path)
parser.add_argument('overlay', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
expected = '53ad8b9adbbf21dfaea77a137026f92aaa75abfe925186e596666d9f41cb2cd8'
if hashlib.sha256(args.base.read_bytes()).hexdigest() != expected:
    parser.error('v6 RF receiver lna.gds checksum mismatch')
if args.output.resolve() in (args.base.resolve(), args.overlay.resolve()):
    parser.error('use a separate output path')
layout = db.Layout()
layout.read(str(args.base))
cell = layout.cell('pt_lna')
bounds = cell.bbox()
overlay = db.Layout()
overlay.read(str(args.overlay))
if layout.dbu != overlay.dbu:
    parser.error('database units differ')
for layer in overlay.layer_infos():
    if layer.datatype != 0 or layer.layer not in {34, 35, 36, 38, 40, 41, 42, 46, 81}:
        parser.error(f'unexpected overlay layer {layer}')
    region = db.Region(overlay.top_cell().begin_shapes_rec(overlay.layer(layer)))
    cell.shapes(layout.layer(layer)).insert(region)
if bounds != cell.bbox():
    parser.error('layout bounds changed')
layout.write(str(args.output))
