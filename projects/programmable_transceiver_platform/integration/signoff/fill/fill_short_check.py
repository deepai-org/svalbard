#!/usr/bin/env python3
"""K10 (v3 plan): dummy fill does not touch real nets, and none sits in a bond opening.

  fill_short_check.py <filled.gds> [--boxes <kset>_ko.json] [--seed] [--json out.json] [--cpus N]

On the filled GDS (project KLayout image, network off):
  1. per layer COMP 22, Poly2 30, Metal1-5 34/36/42/46/81: dummy polygons (datatype 4) touching or overlapping a drawn
     polygon (datatype 0) of the same layer -> must be 0 (a dummy touching a real shape joins its net);
  2. dummy polygons of any of those layers inside or touching a bond opening (Pad 37/0) -> must be 0;
  3. with --boxes (keepout.py json, e.g. fill/analog_ko.json): dummy polygons overlapping a protected box (the
     --fill-assert count, recomputed here from the shapes, not taken from strip_fill's json) -> must be 0.
--seed is the negative control: before checking, one Metal1 dummy square abutting a drawn Metal1 shape, one Metal3
dummy inside a bond opening and (with --boxes) one Metal2 dummy in a protected box are inserted; the check must
then FAIL with exactly those 1/1/1 extra counts. Exit 0 = PASS, 1 = FAIL, 2 = usage/tool error.
"""
import json, os, subprocess, sys

LAYERS = {'COMP': 22, 'Poly2': 30, 'Metal1': 34, 'Metal2': 36, 'Metal3': 42, 'Metal4': 46, 'Metal5': 81}
DUMMY_DT, PAD = 4, (37, 0)
KL_IMAGE = os.environ.get('KL_IMAGE', 'sha256:490e0fc74972de2e995f1fd70e4ae3ed7f4a7457e1d922a999e270d7ec0460d7')


def check(gds, boxes, seed):
    import klayout.db as db
    ly = db.Layout(); ly.read(gds); top = ly.top_cell(); dbu = ly.dbu
    um = lambda v: int(round(v / dbu))
    li = lambda l, d: ly.layer(l, d)
    def reg(l, d):
        r = db.Region(top.begin_shapes_rec(li(l, d)))
        if d == DUMMY_DT: r.merged_semantics = False     # count every dummy polygon, not merged clusters
        return r
    seeded = {}
    if seed:
        m1 = reg(34, 0)
        b = next(iter(m1.each())).bbox()                       # a drawn Metal1 shape; dummy abuts its right edge
        top.shapes(li(34, DUMMY_DT)).insert(db.Box(b.right, b.bottom, b.right + um(1), b.bottom + um(1)))
        seeded['Metal1'] = 1
        pad = reg(*PAD)
        keep = [db.Box(um(b[2]), um(b[3]), um(b[4]), um(b[5])) for b in (boxes or [])]

        def isolated(layer, regions, forbidden):
            # A pad centre can contain routed Metal3. Require one independent fault
            # per seed, without altering any of the measurement regions.
            for region in regions:
                bounds = region.bbox()
                drawn = db.Region(top.begin_shapes_rec_touching(li(layer, 0), bounds))
                safe = (region - forbidden - drawn).sized(-um(0.51))
                for poly in safe.each():
                    centre = poly.bbox().center()
                    x, y = centre.x - um(0.5), centre.y - um(0.5)
                    square = db.Box(x, y, x + um(1), y + um(1))
                    if not (db.Region(square) - region).is_empty():
                        continue
                    if db.Region(square).interacting(forbidden + drawn).is_empty():
                        top.shapes(li(layer, DUMMY_DT)).insert(square)
                        return
            raise ValueError(f'No isolated fault site on layer {layer}')

        if not pad.is_empty():
            isolated(42, (db.Region(p) for p in pad.each()), db.Region(keep))
            seeded['pad'] = 1
        if boxes:
            isolated(36, (db.Region(b) for b in keep), pad)
            seeded['boxes'] = 1
    res = {'gds': gds, 'seeded': seeded, 'touch': {}, 'dummies': {}}
    pad = reg(*PAD).merged()
    alldum = db.Region(); alldum.merged_semantics = False
    per_pad = {}
    for name, l in LAYERS.items():
        dum = reg(l, DUMMY_DT); real = reg(l, 0).merged()
        res['dummies'][name] = dum.count()
        # interacting() counts touching polygons too (shared edge or corner); dummies are separate polygons, unmerged
        res['touch'][name] = dum.interacting(real).count()
        alldum += dum
        per_pad[name] = dum.interacting(pad).count()
    res['in_pad'] = sum(per_pad.values()); res['in_pad_per_layer'] = per_pad
    if boxes:
        kb = db.Region([db.Box(um(b[2]), um(b[3]), um(b[4]), um(b[5])) for b in boxes])
        # fill-script dummies (under the *_FILL cells, + seeded ones in top) = the --fill-assert count (gated);
        # dummies drawn inside the blocks themselves are reported only (in_boxes_block)
        fd = db.Region(); fd.merged_semantics = False
        for l in LAYERS.values():
            it = top.begin_shapes_rec(li(l, DUMMY_DT)); it.unselect_all_cells(); it.select_cells('*_FILL')
            fd += db.Region(it); fd += db.Region(top.shapes(li(l, DUMMY_DT)))
        res['in_boxes'] = fd.overlapping(kb).count()
        res['in_boxes_block'] = alldum.overlapping(kb).count() - res['in_boxes']
    res['fail'] = sum(res['touch'].values()) + res['in_pad'] + res.get('in_boxes', 0)
    return res


if __name__ == '__main__' and os.environ.get('K10_INNER'):          # inside the KLayout container
    a = json.loads(os.environ['K10_INNER'])
    boxes = json.load(open(a['boxes']))['boxes'] if a['boxes'] else None
    print('K10JSON ' + json.dumps(check(a['gds'], boxes, a['seed'])))
    sys.exit(0)

if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('gds'); ap.add_argument('--boxes'); ap.add_argument('--seed', action='store_true')
    ap.add_argument('--json'); ap.add_argument('--cpus', type=int, default=2)
    a = ap.parse_args()
    if a.cpus > 4: sys.exit('cpus > 4 not allowed')
    gds = os.path.realpath(a.gds); me = os.path.realpath(__file__)
    mnt = ['-v', f'{gds}:/in/in.gds:ro', '-v', f'{me}:/k10/k10.py:ro']
    inner = {'gds': '/in/in.gds', 'boxes': None, 'seed': a.seed}
    if a.boxes:
        mnt += ['-v', f'{os.path.realpath(a.boxes)}:/in/boxes.json:ro']; inner['boxes'] = '/in/boxes.json'
    cmd = ['docker', 'run', '--rm', '--network', 'none', '--cpus', str(a.cpus), '--memory', '28g',
           '--user', f'{os.getuid()}:{os.getgid()}', '-e', 'HOME=/tmp', '-e', 'OMP_NUM_THREADS=1',
           '-e', 'K10_INNER=' + json.dumps(inner), *mnt, '--entrypoint', '/bin/bash', KL_IMAGE, '-c',
           'export PATH=$PATH:/foss/tools/klayout LD_LIBRARY_PATH=/foss/tools/klayout; cd /tmp; '
           'klayout -b -zz -r /k10/k10.py']
    p = subprocess.run(cmd, capture_output=True, text=True)
    line = [l for l in p.stdout.splitlines() if l.startswith('K10JSON ')]
    if not line:
        sys.stderr.write(p.stdout[-3000:] + p.stderr[-3000:]); sys.exit(2)
    r = json.loads(line[0][8:]); r['gds'] = gds
    if a.json: json.dump(r, open(a.json, 'w'), indent=1)
    tag = 'NEGATIVE CONTROL ' if a.seed else ''
    print(f"{tag}{'FAIL' if r['fail'] else 'PASS'} K10 {gds}: touch {r['touch']} in_pad {r['in_pad']}"
          f" in_boxes {r.get('in_boxes', 'n/a')} (block-drawn dummies in boxes, not gated: {r.get('in_boxes_block', 'n/a')}) (dummies {sum(r['dummies'].values())}) seeded {r['seeded']}")
    sys.exit(1 if r['fail'] else 0)
