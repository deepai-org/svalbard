#!/usr/bin/env python3
"""Strict 0.000 um drop-in parity + M4/M5 OBS diff checker vs v4 pt_lc_qvco5.gds.
Runs inside KLayout (ANALOG_IMAGE) and emits JSON + pass/fail exit code."""
import json, os, subprocess, sys
from pathlib import Path

REPO = Path('/home/ubuntu/svalbard-v5b-qvco')
TIMING = REPO / 'projects/programmable_transceiver_platform/analog/timing'
sys.path.insert(0, str(TIMING))
import timing_flow as tf

KL_SCRIPT = r"""
import klayout.db as db, json, sys

ref_path, cand_path, out_json = sys.argv[1], sys.argv[2], sys.argv[3]
ly_ref = db.Layout(); ly_ref.read(ref_path)
ly_cnd = db.Layout(); ly_cnd.read(cand_path)
c_ref = ly_ref.cell('pt_lc_qvco5')
c_cnd = ly_cnd.cell('pt_lc_qvco5')
dbu = ly_ref.dbu
assert abs(dbu - ly_cnd.dbu) < 1e-12

def box_um(b):
    return [round(b.left*dbu, 4), round(b.bottom*dbu, 4), round(b.right*dbu, 4), round(b.top*dbu, 4)]

bb_ref = box_um(c_ref.bbox())
bb_cnd = box_um(c_cnd.bbox())
bbox_parity = (bb_ref == bb_cnd)

LBL_LAYERS = {'M1': (34, 10), 'M2': (36, 10), 'M3': (42, 10), 'M4': (46, 10), 'M5': (81, 10)}
MET_LAYERS = {'M1': (34, 0), 'M2': (36, 0), 'M3': (42, 0), 'M4': (46, 0), 'M5': (81, 0)}

def get_pins(ly, cell):
    pins = {}
    for lname, (l, d) in LBL_LAYERS.items():
        li = ly.find_layer(l, d)
        if li is None: continue
        mi = ly.find_layer(*MET_LAYERS[lname])
        mreg = db.Region(cell.begin_shapes_rec(mi)) if mi is not None else db.Region()
        for s in cell.shapes(li).each():
            if s.is_text():
                t = s.text
                pt_box = db.Box(t.x - 10, t.y - 10, t.x + 10, t.y + 10)
                # Find metal shape bbox intersecting label point
                hit = mreg.interacting(db.Region(pt_box))
                pins[t.string] = dict(layer=lname, x=round(t.x*dbu, 4), y=round(t.y*dbu, 4),
                                      metal_bbox=box_um(hit.bbox()) if not hit.is_empty() else None)
    return pins

pins_ref = get_pins(ly_ref, c_ref)
pins_cnd = get_pins(ly_cnd, c_cnd)
pin_diffs = {}
for k in sorted(set(pins_ref) | set(pins_cnd)):
    if pins_ref.get(k) != pins_cnd.get(k):
        pin_diffs[k] = dict(ref=pins_ref.get(k), cand=pins_cnd.get(k))
pin_parity = (len(pin_diffs) == 0 and len(pins_ref) == 19)

# Keep-out markers parity (IND_MK 151/5, PMNDMY 152/5)
marker_xor = {}
for mname, (l, d) in (('IND_MK', (151, 5)), ('PMNDMY', (152, 5))):
    r1 = db.Region(c_ref.begin_shapes_rec(ly_ref.find_layer(l, d)))
    r2 = db.Region(c_cnd.begin_shapes_rec(ly_cnd.find_layer(l, d)))
    x = r1 ^ r2
    marker_xor[mname] = dict(xor_area_um2=round(x.area() * dbu * dbu, 6), xor_count=x.count())
marker_parity = all(v['xor_area_um2'] == 0.0 for v in marker_xor.values())

# M4 (46/0) and M5 (81/0) OBS diff vs v4!
obs_diff = {}
supply_pins = ('VDD', 'VDDB', 'VSS')
all_pins = sorted(pins_ref.keys())
rf_box = db.Box(int(round(0.0/dbu)), int(round(-2.5/dbu)), int(round(162.5/dbu)), int(round(238.0/dbu)))

for lname, (l, d) in (('M4', (46, 0)), ('M5', (81, 0))):
    r1 = db.Region(c_ref.begin_shapes_rec(ly_ref.find_layer(l, d)))
    r2 = db.Region(c_cnd.begin_shapes_rec(ly_cnd.find_layer(l, d)))
    diff = (r1 ^ r2).merged()
    added = (r2 - r1).merged()
    removed = (r1 - r2).merged()
    near_supply_5um = 0
    near_any_pin_5um = 0
    near_any_pin_50um = 0
    min_dist_supply_um = None
    min_dist_any_pin_um = None
    for pname in all_pins:
        p = pins_ref[pname]
        px, py = int(round(p['x']/dbu)), int(round(p['y']/dbu))
        # Check metal pin edge region within 5 um and 50 um of pin point
        h5 = diff & db.Region(db.Box(px - int(5.0/dbu), py - int(5.0/dbu), px + int(5.0/dbu), py + int(5.0/dbu)))
        h50 = diff & db.Region(db.Box(px - int(50.0/dbu), py - int(50.0/dbu), px + int(50.0/dbu), py + int(50.0/dbu)))
        if not h5.is_empty():
            near_any_pin_5um += h5.count()
            if pname in supply_pins:
                near_supply_5um += h5.count()
        if not h50.is_empty():
            near_any_pin_50um += h50.count()
        if not diff.is_empty():
            dbx = diff.bbox()
            dx = max(0, dbx.left - px, px - dbx.right) * dbu
            dy = max(0, dbx.bottom - py, py - dbx.top) * dbu
            dist = round((dx*dx + dy*dy)**0.5, 3)
            if min_dist_any_pin_um is None or dist < min_dist_any_pin_um:
                min_dist_any_pin_um = dist
            if pname in supply_pins and (min_dist_supply_um is None or dist < min_dist_supply_um):
                min_dist_supply_um = dist
    outside_rf = (diff - db.Region(rf_box)).merged()
    obs_diff[lname] = dict(
        xor_shapes=diff.count(),
        xor_area_um2=round(diff.area() * dbu * dbu, 3),
        added_area_um2=round(added.area() * dbu * dbu, 3),
        removed_area_um2=round(removed.area() * dbu * dbu, 3),
        diff_bbox_um=box_um(diff.bbox()) if not diff.is_empty() else None,
        outside_rf_core_shapes=outside_rf.count(),
        outside_rf_core_area_um2=round(outside_rf.area() * dbu * dbu, 6),
        near_supply_pin_5um=near_supply_5um,
        near_any_pin_5um=near_any_pin_5um,
        near_any_pin_50um=near_any_pin_50um,
        min_dist_to_supply_pin_um=min_dist_supply_um,
        min_dist_to_any_pin_um=min_dist_any_pin_um,
    )

obs_pass = all(v['near_supply_pin_5um'] == 0 and v['near_any_pin_5um'] == 0 and v['outside_rf_core_shapes'] == 0
               for v in obs_diff.values())

report = dict(
    bbox_ref_um=bb_ref,
    bbox_cand_um=bb_cnd,
    bbox_parity_0um=bbox_parity,
    pin_count_ref=len(pins_ref),
    pin_count_cand=len(pins_cnd),
    pin_parity_0um=pin_parity,
    pin_diffs=pin_diffs,
    marker_xor=marker_xor,
    marker_parity_0um=marker_parity,
    obs_diff=obs_diff,
    obs_pass=obs_pass,
    ALL_PASS=bool(bbox_parity and pin_parity and marker_parity and obs_pass),
)
open(out_json, 'w').write(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
"""

def check(ref_gds, cand_gds, out_json):
    ref_gds, cand_gds, out_json = Path(ref_gds).resolve(), Path(cand_gds).resolve(), Path(out_json).resolve()
    out_json.parent.mkdir(parents=True, exist_ok=True)
    scr = out_json.parent / '_kl_parity.py'
    scr.write_text(KL_SCRIPT)
    cmd = ['docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '4g',
           '--user', f'{os.getuid()}:{os.getgid()}', '-e', 'HOME=/tmp',
           '--entrypoint', '/bin/bash',
           '-v', f'{ref_gds.parent}:/ref:ro',
           '-v', f'{cand_gds.parent}:/cand:ro',
           '-v', f'{out_json.parent}:/out',
           tf.ANALOG_IMAGE,
           '-c', f'export PATH=$PATH:/foss/tools/klayout LD_LIBRARY_PATH=/foss/tools/klayout; '
                 f'klayout -b -r /out/_kl_parity.py -rd x=1 -- /ref/{ref_gds.name} /cand/{cand_gds.name} /out/{out_json.name}']
    # Note: KLayout passes args via -rd or python sys.argv? Let's pass paths via env vars!
    cmd[-1] = (f'export PATH=$PATH:/foss/tools/klayout LD_LIBRARY_PATH=/foss/tools/klayout; '
               f'python3 -c "import klayout.db as db" >/dev/null 2>&1 || true; '
               f'REF_GDS=/ref/{ref_gds.name} CAND_GDS=/cand/{cand_gds.name} OUT_JSON=/out/{out_json.name} '
               f'klayout -b -r /out/_kl_parity.py')
    scr.write_text(KL_SCRIPT.replace("ref_path, cand_path, out_json = sys.argv[1], sys.argv[2], sys.argv[3]",
                                     "import os; ref_path, cand_path, out_json = os.environ['REF_GDS'], os.environ['CAND_GDS'], os.environ['OUT_JSON']"))
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    print(r.stdout)
    if r.returncode != 0:
        print(r.stderr, file=sys.stderr)
        sys.exit(r.returncode)
    return json.loads(out_json.read_text())

if __name__ == '__main__':
    check(sys.argv[1], sys.argv[2], sys.argv[3])
