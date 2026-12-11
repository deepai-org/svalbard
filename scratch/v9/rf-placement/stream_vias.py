"""Check exact physical GF180 cut rectangles for frozen DEF routes."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re
import sys
import klayout.db as db

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'projects/programmable_transceiver_platform/integration/assembly'))
from route_rc_gate import parse_def

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('run', type=Path)
parser.add_argument('gds', type=Path)
parser.add_argument('--drop-first-cut', action='store_true')
a = parser.parse_args()
def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

fixed = set(json.loads((a.run / 'fixed_names.json').read_text()))
strict = json.loads((a.run / 'strict.json').read_text())
protected = fixed.intersection(strict['metrics_v8_candidate'])
deff = a.run / 'route/routed.def'
if digest(deff) != strict['candidate_def_sha256'] or len(fixed) != 813 or len(protected) != 23:
    raise ValueError('wrong DEF or route set')
_, routes = parse_def(deff, fixed)
ly = db.Layout()
ly.read(str(a.gds))
cell = ly.cell('pt_top_wiring')
instances = [i for i in ly.cell('pt_chip_top').each_inst() if i.cell == cell]
if ly.dbu != .001 or len(instances) != 1 or instances[0].cplx_trans != db.ICplxTrans():
    raise ValueError('unexpected routing hierarchy')
cuts = set()
for k, number in enumerate((35, 38, 40, 41), 1):
    for p in db.Region(cell.begin_shapes_rec(ly.layer(number, 0))).each():
        b = p.bbox()
        if p.is_box() and b.width() == b.height() == 260:
            cuts.add((k, b.center().x, b.center().y))
owners = {}
repeats = []
report = {}
missing = []
dropped = None
for name in sorted(fixed):
    counts = collections.Counter()
    lengths = collections.Counter()
    for layer, (x,y), (u,v), width in routes[name]['segs']:
        lengths[layer] += abs(x-u) + abs(y-v)
    for k, (x,y), count, via in routes[name]['vias']:
        if re.fullmatch(r'Via[1-4]_[HV]{2}', via):
            nx = ny = 1
        elif re.fullmatch(r'HMC_Via[1-4]_[12]X2', via):
            nx, ny = map(int, via.rsplit('_',1)[1].split('X'))
        else:
            raise ValueError(via)
        if count != nx*ny:
            raise ValueError('cut count mismatch')
        counts[via] += 1
        for i in range(nx):
            for j in range(ny):
                key = k, x+(2*i-nx+1)*260, y+(2*j-ny+1)*260
                if a.drop_first_cut and dropped is None and name in protected and key in cuts:
                    cuts.remove(key)
                    dropped = key
                if key not in cuts:
                    missing.append([name, via, *key])
                if name in owners.get(key, ()):
                    repeats.append([name, via, *key])
                owners.setdefault(key, set()).add(name)
    report[name] = dict(protected=name in protected, via_counts=counts, wire_nm=lengths)
shared = [[*key, sorted(value)] for key, value in owners.items() if len(value)>1]
print(json.dumps(dict(gds_sha256=digest(a.gds), def_sha256=digest(deff), dropped=dropped,
                      repeated=repeats, distinct_cuts=len(owners), missing=missing, shared=shared, nets=report),indent=2))
sys.exit(int(bool(missing or shared or any(r[0] in protected for r in repeats))))
