"""Compare embedded masters against delivered physical geometry."""
import argparse
import hashlib
import json
from pathlib import Path

import klayout.db as db


def read_layout(path):
    layout = db.Layout()
    layout.read(str(path))
    return layout


def region(layout, cell, key):
    layer = layout.find_layer(*key)
    return db.Region() if layer is None else db.Region(cell.begin_shapes_rec(layer))


parser = argparse.ArgumentParser()
parser.add_argument('chip', type=Path)
parser.add_argument('master_dir', type=Path)
parser.add_argument('--masters', nargs='+', default=['pll_ring', 'pll_ring_core'])
args = parser.parse_args()
chip = read_layout(args.chip)
used = {index for top in chip.top_cells() for index in top.called_cells()}
result = {}
for name in args.masters:
    path = args.master_dir / (name + '.gds')
    master = read_layout(path)
    source = master.cell('pt_' + name)
    target = chip.cell(source.name)
    if target is None or target.cell_index() not in used or chip.dbu != master.dbu:
        raise ValueError(f'{source.name} missing from chip hierarchy or database unit mismatch')
    keys = {(k.layer, k.datatype) for layout in (chip, master) for k in layout.layer_infos()}
    diff = {}
    for key in sorted(keys):
        delta = region(chip, target, key) ^ region(master, source, key)
        if not delta.is_empty():
            diff[str(key)] = delta.count()
    result[name] = dict(master_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), differing_layers=diff)
print(json.dumps(result, indent=2))
raise SystemExit(any(entry['differing_layers'] for entry in result.values()))
