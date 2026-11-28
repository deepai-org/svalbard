# Circuit-under-pad audit for wedge bonding (MANDATE 2): nothing under a Pad opening (37/0) except the pad stack of the
# stock GF180 IO bond pad Bondpad_5LM (gf180mcu_fd_io.gds, the pad all stock gf180mcu_fd_io__* cells use): under its
# 60 x 60 um opening Metal2/3/4/5 plates and the Via2/3/4 arrays, nothing else (no FEOL, no Metal1, no Via1).
# KLayout python:  klayout -b -r cup_audit.py -rd inp=<gds> -rd ref=<gf180mcu_fd_io.gds> -rd out=<json> [-rd man=<manifest.json>]
# For every opening: owning top-level instance, and per layer the shapes under it that the reference stack (best of the
# 8 orientations, centred on the opening) does not have: area, bbox, source cells, shortest one-direction move that
# clears them out of the opening. Openings of another size: the reference's layer class instead of its geometry,
# i.e. Metal2-5 each one solid plate covering the opening, Via2-4 cuts of the reference cut size on the reference pitch
# (no closer than its cut spacing) between two such plates; anything else (FEOL, markers, Metal1, Via1, partial or patterned metal, dummy fill) counts.
# Also: reference shapes missing (reported, not counted), and the GUARD_RING_MK (167/5) extent.
import pya, json, time
T0 = time.time(); LIM = int(globals().get('limit', '0'))
LAYERS = {'COMP': (22, 0), 'Poly2': (30, 0), 'Nwell': (21, 0), 'DNwell': (12, 0), 'LVPwell': (204, 0), 'Nplus': (32, 0),
          'Pplus': (31, 0), 'Dualgate': (55, 0), 'SAB': (49, 0), 'ESD': (24, 0), 'Resistor': (62, 0), 'RES_MK': (110, 5),
          'CAP_MK': (117, 5), 'MIM_L_MK': (117, 10), 'FuseTop': (75, 0), 'Contact': (33, 0), 'Metal1': (34, 0), 'Via1': (35, 0),
          'Metal2': (36, 0), 'Via2': (38, 0), 'Metal3': (42, 0), 'Via3': (40, 0), 'Metal4': (46, 0), 'Via4': (41, 0),
          'Metal5': (81, 0), 'Via5': (82, 0), 'MetalTop': (53, 0),
          'COMP_dummy': (22, 4), 'Poly2_dummy': (30, 4), 'Metal1_dummy': (34, 4), 'Metal2_dummy': (36, 4),
          'Metal3_dummy': (42, 4), 'Metal4_dummy': (46, 4), 'Metal5_dummy': (81, 4)}
EPS = 0.01   # um^2: area below this is rounding
# reference stack, centred on its opening, in um-free integer dbu of the reference layout (both 0.001)
rl = pya.Layout(); rl.read(ref); rc = rl.cell('Bondpad_5LM')
rop = pya.Region(rc.begin_shapes_rec(rl.layer(37, 0))); rop.merge(); rob = rop.bbox(); c0 = rob.center()
sh0 = pya.ICplxTrans(1, 0, False, -c0.x, -c0.y)
REF = {}
for k, ld in LAYERS.items():
    li = rl.find_layer(*ld)
    if li is None: continue
    r = pya.Region(rc.begin_shapes_rec(li)); r.merge(); r = (r & rop).transformed(sh0)
    if not r.is_empty(): REF[k] = r
ROP = rop.transformed(sh0)
# layer class of the reference, for openings of another size: solid Metal2-5 plates covering the opening, Via2-4 cuts of
# the reference's cut size and spacing, each between two such plates
PLATES = ['Metal2', 'Metal3', 'Metal4', 'Metal5']; VIAS = {'Via2': ('Metal2', 'Metal3'), 'Via3': ('Metal3', 'Metal4'), 'Via4': ('Metal4', 'Metal5')}
def ref_vias(cell, li):
    """cut width/height and the smallest cut-to-cut gap in a row (sx) and a column (sy) of the reference array (staggered)"""
    bb = [q.bbox() for q in pya.Region(cell.begin_shapes_rec(li)).each()]
    rows, cols = {}, {}
    for b in bb: rows.setdefault(b.bottom, []).append(b); cols.setdefault(b.left, []).append(b)
    sx = min(r[i + 1].left - r[i].right for r in (sorted(v, key=lambda b: b.left) for v in rows.values()) for i in range(len(r) - 1))
    sy = min(c[i + 1].bottom - c[i].top for c in (sorted(v, key=lambda b: b.bottom) for v in cols.values()) for i in range(len(c) - 1))
    return dict(w=bb[0].width(), h=bb[0].height(), sx=sx, sy=sy)
VREF = {v: ref_vias(rc, rl.find_layer(*LAYERS[v])) for v in VIAS}
ORIENT = [pya.ICplxTrans(1, a, m, 0, 0) for m in (False, True) for a in (0, 90, 180, 270)]

ly = pya.Layout(); ly.read(inp); top = ly.top_cell(); dbu = ly.dbu
assert abs(dbu - rl.dbu) < 1e-9
mani = json.load(open(man))['instances'] if globals().get('man') else []
idx = {k: ly.find_layer(*v) for k, v in LAYERS.items()}
um = lambda b: [round(v * dbu, 2) for v in (b.left, b.bottom, b.right, b.top)]
def class_check(act, pb, pr):
    """shapes under an opening of non-reference size that break the reference's layer class: {layer: region}"""
    bad = {}; full = {}
    for k, r in act.items():
        if k in PLATES:
            full[k] = (pr - r).is_empty() and r.count() == 1
            if not full[k]: bad[k] = r
        elif k not in VIAS: bad[k] = r
    for v, (lo, hi) in VIAS.items():
        if v not in act: continue
        f = VREF[v]; li = idx[v]
        cuts = pya.Region(top.begin_shapes_rec_overlapping(li, pb)); cuts.merge(); cuts = cuts.interacting(pr)
        bb = [q.bbox() for q in cuts.each()]
        ok = bool(full.get(lo) and full.get(hi)) and all(b.width() == f['w'] and b.height() == f['h'] for b in bb)
        ok = ok and cuts.space_check(min(f['sx'], f['sy'])).is_empty()    # no denser than the reference array
        if not ok: bad[v] = act[v]
    return bad
def under(li, pb, pr):
    if li is None: return pya.Region()
    r = pya.Region(top.begin_shapes_rec_overlapping(li, pb)); r.merge(); return r & pr
def cells_of(li, reg, pb):
    c = {}; it = top.begin_shapes_rec_overlapping(li, pb)
    while not it.at_end():
        q = it.shape().polygon; s = pya.Region(q.transformed(it.trans())) if q is not None else pya.Region()
        if not (s & reg).is_empty(): c[it.cell().name] = c.get(it.cell().name, 0) + 1
        it.next()
    return dict(sorted(c.items(), key=lambda kv: -kv[1])[:6])
# bond openings: Pad shapes outside the seal ring (its Pad-layer frame around the die is not a bond opening)
pads = pya.Region(); seal = pya.Region(); pit = top.begin_shapes_rec(ly.find_layer(37, 0))
while not pit.at_end():
    names = [ly.cell(e.cell_inst().cell_index).name for e in pit.path()] + [ly.cell(pit.cell_index()).name]
    q = pit.shape().polygon
    if q is not None: (seal if any(n.startswith('sealring') for n in names) else pads).insert(q.transformed(pit.trans()))
    pit.next()
pads.merge(); seal.merge()
insts = [(i, i.bbox()) for i in top.each_inst()]
rows = []
print(f'read+setup {time.time()-T0:.0f}s, {pads.count()} openings', flush=True)
for p in pads.each():
    if LIM and len(rows) >= LIM: break
    tp = time.time()
    pr = pya.Region(p); pb = pr.bbox(); cen = pb.center()
    own = [(b.area(), i) for i, b in insts if b.contains(pb.p1) and b.contains(pb.p2)]
    own = min(own, key=lambda x: x[0])[1] if own else None
    oname = None
    if own:
        ob = own.dbbox()
        oname = next((m['name'] for m in mani if abs(m['bbox'][0] - ob.left) < 0.05 and abs(m['bbox'][1] - ob.bottom) < 0.05), None)
        oname = oname or next((m['name'] for m in mani if m.get('master') == own.cell.name and abs(m['bbox'][0] - ob.left) < 2 and abs(m['bbox'][1] - ob.bottom) < 2), None)
    pit = top.begin_shapes_rec_overlapping(ly.find_layer(37, 0), pb); pcells = set()
    while not pit.at_end():
        pcells.add(ly.cell(pit.cell_index()).name if pit.cell_index() != top.cell_index() else top.name)
        # the cell that holds the opening shape, and its parent chain up to the top
        pcells.add('/'.join(ly.cell(e.cell_inst().cell_index).name for e in pit.path()))
        pit.next()
    act = {k: under(li, pb, pr) for k, li in idx.items()}
    act = {k: r for k, r in act.items() if r.area() * dbu * dbu > EPS}
    same = abs(pb.width() - rob.width()) <= 10 and abs(pb.height() - rob.height()) <= 10 and abs(pr.area() - ROP.area()) <= 0.05 * ROP.area()
    best = None
    if same:
        for t in ORIENT:
            tt = pya.ICplxTrans(1, 0, False, cen.x, cen.y) * t
            extra = {k: r - REF[k].transformed(tt) if k in REF else r for k, r in act.items()}
            score = sum(r.area() for r in extra.values())
            if best is None or score < best[0]: best = (score, tt, extra)
        _, tt, extra = best
        missing = {k: round((REF[k].transformed(tt) & pr - act.get(k, pya.Region())).area() * dbu * dbu, 1) for k in REF}
        missing = {k: v for k, v in missing.items() if v > EPS}
    else:
        extra, missing = class_check(act, pb, pr), None
    bad = {}
    for k, r in extra.items():
        a = r.area() * dbu * dbu
        if a <= EPS: continue
        b = r.bbox(); mv = min(b.right - pb.left, pb.right - b.left, b.top - pb.bottom, pb.top - b.bottom) * dbu
        bad[k] = dict(area_um2=round(a, 2), polygons=r.count(), bbox=um(b), clear_move_um=round(mv, 2), cells=cells_of(idx[k], r, pb))
    rows.append(dict(opening=um(pb), size_um=[round(pb.width() * dbu, 2), round(pb.height() * dbu, 2)], inst=oname,
                     cell=own.cell.name if own else None, pad_cells=sorted(pcells), reference_geometry=same,
                     layers_under={k: round(r.area() * dbu * dbu, 1) for k, r in act.items()},
                     non_stack=bad, reference_missing=missing))
    print(f'opening {len(rows)} {own.cell.name if own else None} {time.time()-tp:.1f}s', flush=True)
gi = ly.find_layer(167, 5); g = pya.Region(top.begin_shapes_rec(gi)) if gi is not None else pya.Region(); g.merge()
res = dict(gds=inp, seal_ring_pad_frames_excluded=seal.count(), reference=dict(cell='Bondpad_5LM', opening_um=um(rob), layers={k: round(r.area() * dbu * dbu, 1) for k, r in REF.items()}),
           openings=len(rows), openings_with_non_stack=sum(1 for r in rows if r['non_stack']), pads=rows,
           guard_ring_mk=dict(polygons=g.count(), area_um2=round(g.area() * dbu * dbu), bbox=um(g.bbox())))
json.dump(res, open(out, 'w'), indent=1)
print(f"{len(rows)} openings, {res['openings_with_non_stack']} with non-pad-stack shapes -> {out}")
