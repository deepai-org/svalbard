"""Pad-opening keep-out (CUP.1a, wedge bonding; preroute.sh context check). KLayout python:
    klayout -b -zz -r pad_keepout.py -rd inp=<placed or chip GDS> -rd out=<json>
For every Pad (37/0) opening of every placed cell (stock IO, custom pad families, test / characterisation pads), nothing on
Metal1-5 / Via1-4 may lie under the opening except shapes of the cell that owns that opening (the placed pad cell: the
top-level instance, or the cell placed inside the provider ring; its own stack is audited separately by precheck
cup_audit.py). Anything from any other cell (pt_pdn, pt_top_wiring,
pt_island_bar, plates / trunks, antenna diodes, neighbours) or from the top cell itself is a violation. Pad-layer rings
(the seal ring's frame: a Pad polygon with a hole) are not openings. Prints 'PAD KEEPOUT PASS' / 'FAIL' and the per-cell
counts. Tier 2: for an opening owned by a non-pad-family cell (test / characterisation blocks such as pt_char_rffet),
the owner's own shapes under it must be exactly the stock Bondpad_5LM stack. Writes the violations (owner, offending cell, layer, area, bbox) to <out>."""
import pya, json, collections
LAY = {'Metal1': (34, 0), 'Via1': (35, 0), 'Metal2': (36, 0), 'Via2': (38, 0), 'Metal3': (42, 0), 'Via3': (40, 0),
       'Metal4': (46, 0), 'Via4': (41, 0), 'Metal5': (81, 0)}
g = globals()
CONTAINERS = ('retained_provider_ring',)
NOT_PADS = ('sealring', 'gf180mcu_ws_ip__')        # Pad-layer pieces of the seal ring / shuttle marks are not openings
ly = pya.Layout(); ly.read(g['inp']); top = ly.top_cell(); dbu = ly.dbu
pad = ly.find_layer(37, 0)
key = lambda path: tuple((e.inst().cell_index, str(e.specific_trans())) for e in path)
ops = []          # (region, owner path key, owner cell name)
it = top.begin_shapes_rec(pad) if pad is not None else None
while it is not None and not it.at_end():
    sh = it.shape()
    if sh.is_polygon() or sh.is_box() or sh.is_path():
        poly = sh.polygon.transformed(it.trans())
        if poly.holes() == 0:
            path = it.path()
            # the owner is the placed pad cell: the top-level instance, or the cell placed inside a container (the
            # provider ring holds the stock IO cells)
            d = 1 if path and path[0].inst().cell.name.startswith(CONTAINERS) and len(path) > 1 else 0
            own = path[:d + 1]; owner = own[-1].inst().cell.name if own else top.name
            if not owner.startswith(NOT_PADS):
                ops.append((pya.Region(poly), key(own), owner))
    it.next()
viol = []; cnt = collections.Counter()
for reg, okey, owner in ops:
    b = reg.bbox()
    for ln, L in LAY.items():
        li = ly.find_layer(*L)
        if li is None: continue
        it = top.begin_shapes_rec_touching(li, b)
        while not it.at_end():
            path = it.path(); pk = key(path)
            if pk[:len(okey)] != okey:           # not inside the owner's subtree
                q = it.shape().polygon
                if q is not None:
                    hit = pya.Region(q.transformed(it.trans())) & reg
                    if not hit.is_empty():
                        src = path[0].inst().cell.name if path else top.name
                        a = hit.area() * dbu * dbu
                        if a > 1e-4:
                            viol.append(dict(owner=owner, cell=src, layer=ln, area_um2=round(a, 3),
                                             opening=[round(v * dbu, 2) for v in (b.left, b.bottom, b.right, b.top)]))
                            cnt[(src, ln)] += 1
            it.next()
# tier 2 (non-pad-family cells: test / characterisation blocks, e.g. pt_char_rffet): the owner's own shapes under its
# opening must be exactly the stock Bondpad_5LM stack (best of 8 orientations); pad families (pad_*) and stock IO are
# covered by pad_cup check / precheck cup_audit at publish
import sys; sys.path.insert(0, g.get('asm', '/a')); import pad_cup
R = pad_cup.ref_stack(dbu)
for reg, okey, owner in ops:
    if owner.startswith(('pad_', 'gf180mcu_fd_io', 'Bondpad')) or not okey: continue
    b = reg.bbox(); c = b.center()
    std = (reg ^ R['op'].moved(c.x, c.y)).is_empty()
    own = {}
    for ln, L in LAY.items():
        li = ly.find_layer(*L)
        if li is None: continue
        r = pya.Region(); it = top.begin_shapes_rec_touching(li, b)
        while not it.at_end():
            if key(it.path())[:len(okey)] == okey and it.shape().polygon is not None: r.insert(it.shape().polygon.transformed(it.trans()))
            it.next()
        own[L] = r.merged() & reg
    if std:      # stock 60 x 60 opening: exactly the stock stack
        best = None
        for t in (pya.ICplxTrans(1, a, m, c.x, c.y) for m in (False, True) for a in (0, 90, 180, 270)):
            bad = {L: (r ^ R[L].transformed(t)) if L in R else r for L, r in own.items()}
            tot = sum(x.area() for x in bad.values())
            if best is None or tot < best[0]: best = (tot, bad)
        bad = best[1]
    else:        # other sizes (50 x 50 test pads): the stock stack's layer class (as cup_audit): solid Metal2-5 plates covering
        bad = {}  # the opening, Via2-4 only between two such plates, nothing on Metal1 / Via1
        full = {L: (reg - r).is_empty() for L, r in own.items() if L in ((36, 0), (42, 0), (46, 0), (81, 0))}
        for L, r in own.items():
            if r.is_empty(): continue
            if L in ((34, 0), (35, 0)): bad[L] = r
            elif L in full and not full[L]: bad[L] = r
            elif L in ((38, 0), (40, 0), (41, 0)):
                lo, hi = {(38, 0): ((36, 0), (42, 0)), (40, 0): ((42, 0), (46, 0)), (41, 0): ((46, 0), (81, 0))}[L]
                if not (full.get(lo) and full.get(hi)): bad[L] = r
    for L, r in bad.items():
        a = r.area() * dbu * dbu
        if a > 1e-4:
            ln = next(k for k, v in LAY.items() if v == L)
            viol.append(dict(owner=owner, cell=owner, layer=ln, area_um2=round(a, 3), tier=2, stock_opening=std, opening=[round(v * dbu, 2) for v in (b.left, b.bottom, b.right, b.top)]))
            cnt[(owner + ' (own, tier 2)', ln)] += 1
n1 = sum(1 for v in viol if v.get('tier', 1) == 1); n2 = len(viol) - n1
json.dump(dict(inp=g['inp'], openings=len(ops), violations=len(viol), tier1_foreign=n1, tier2_own_non_stock=n2, by_cell_layer={f'{c}/{l}': n for (c, l), n in cnt.items()},
               items=viol[:500]), open(g['out'], 'w'), indent=1)
print(f'{len(ops)} openings, {len(viol)} foreign shapes under openings')
for (c, l), n in cnt.most_common(20): print(f'  {n:5d} {c:28s} {l}')
print(f'tier 1 (foreign metal) {n1}, tier 2 (test-pad own non-stock) {n2}')
print('PAD KEEPOUT TIER1', 'PASS' if not n1 else 'FAIL')
print('PAD KEEPOUT', 'PASS' if not viol else 'FAIL')
