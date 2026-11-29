#!/usr/bin/env python3
"""Replay a recorded antenna patch on a block GDS, deterministically (v0 pt_wiredtx8, 2026-11-29).

  antenna_patch_apply.py <pre-patch.gds> <patch.json> <out.gds>

patch.json (written from antenna_diode_insert.py placements plus the jumper search): 'sites' = [{cell, template
(antd_m3 | antd_m4), x, y (um, in the cell), rot (deg)}] -> one instance of verification/antd_templates/<template>.gds
in that cell; 'jumpers' = [{cell, track_top: [x0,y0,x1,y1] (um, top coordinates of the Metal4 track), gap_x (um)}] ->
the cell's Metal4 is cut over [gap_x, gap_x+0.6] across the track and bridged on Metal5 with two Via4 (0.26 um).
The GDS is written without timestamps, so the same inputs give the same sha256.  Runs KLayout from the analog image."""
import json, os, subprocess, sys, tempfile
from pathlib import Path

IMAGE = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
INNER = r'''
import klayout.db as db, json
P = json.load(open('/w/patch.json'))
ly = db.Layout(); ly.read('/w/in.gds'); top = ly.cell(P['top']); dbu = ly.dbu; um = lambda v: int(round(v / dbu))
tm = {}
for k in ('antd_m3', 'antd_m4'):
    t = db.Layout(); t.read(f'/w/{k}.gds'); c = ly.create_cell(f"{P['top']}__{k}"); c.copy_tree(t.top_cell()); tm[k] = c
for s in P['sites']:
    tr = db.ICplxTrans(db.Vector(um(s['x']), um(s['y']))) * db.ICplxTrans(1, s['rot'], False, 0, 0)
    ly.cell(s['cell']).insert(db.CellInstArray(tm[s['template']].cell_index(), tr))
M4, V4, M5 = ly.layer(46, 0), ly.layer(41, 0), ly.layer(81, 0)
for j in P['jumpers']:
    x0, y0, x1, y1 = j['track_top']; yc = (y0 + y1) / 2; gx0 = j['gap_x']; gx1 = gx0 + 0.6; a, b = gx0 - 0.3, gx1 + 0.3
    gap = db.Box(um(gx0), um(y0), um(gx1), um(y1))
    owner = ly.cell(j['cell'])
    insts = [i for i in top.each_inst() if i.cell_index == owner.cell_index()]
    assert len(insts) == 1 and insts[0].size() == 1, j['cell']
    inv = insts[0].cplx_trans.inverted()
    lg = gap.transformed(inv)
    for sh in list(owner.shapes(M4).each_overlapping(lg)):
        r = db.Region(sh.polygon) - db.Region(lg); sh.delete()
        for q in r.each(): owner.shapes(M4).insert(q)
    for vx in (a, b):
        owner.shapes(V4).insert(db.Box(um(vx - 0.13), um(yc - 0.13), um(vx + 0.13), um(yc + 0.13)).transformed(inv))
    owner.shapes(M5).insert(db.Box(um(a - 0.25), um(yc - 0.22), um(b + 0.25), um(yc + 0.22)).transformed(inv))
o = db.SaveLayoutOptions(); o.gds2_write_timestamps = False
ly.write('/w/out.gds', o)
'''


def run(src, patch, dst):
    here = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as td:
        os.chmod(td, 0o777)
        Path(td, 'ap.py').write_text(INNER)
        Path(td, 'in.gds').write_bytes(Path(src).read_bytes()); Path(td, 'patch.json').write_text(Path(patch).read_text())
        for k in ('antd_m3', 'antd_m4'):
            Path(td, f'{k}.gds').write_bytes((here / 'antd_templates' / f'{k}.gds').read_bytes())
        r = subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--user', f'{os.getuid()}:{os.getgid()}', '-v', f'{td}:/w',
                            '--entrypoint', '/bin/bash', IMAGE, '-c',
                            'export LD_LIBRARY_PATH=/foss/tools/klayout PYTHONPATH=/foss/tools/klayout/pymod; python3 /w/ap.py'],
                           capture_output=True, text=True, timeout=3600)
        if r.returncode or not Path(td, 'out.gds').exists():
            raise RuntimeError(r.stdout[-3000:] + r.stderr[-3000:])
        Path(dst).write_bytes(Path(td, 'out.gds').read_bytes())


if __name__ == '__main__':
    run(*sys.argv[1:4])
