"""Pad-opening keep-out (CUP.1a, wedge bonding; preroute.sh context check). KLayout python:
    klayout -b -zz -r pad_keepout.py -rd inp=<placed or chip GDS> -rd out=<json>
For every Pad (37/0) opening of every placed cell (stock IO, custom pad families, test / characterisation pads), nothing on
Metal1-5 / Via1-4 may lie under the opening except shapes of the cell that owns that opening (the placed pad cell: the
top-level instance, or the cell placed inside the provider ring; its own stack is audited separately by precheck
cup_audit.py). Anything from any other cell (pt_pdn, pt_top_wiring,
pt_island_bar, plates / trunks, antenna diodes, neighbours) or from the top cell itself is a violation. Pad-layer rings
(the seal ring's frame: a Pad polygon with a hole) are not openings. Prints 'PAD KEEPOUT PASS' / 'FAIL' and the per-cell
counts; writes the violations (owner, offending cell, layer, area, bbox) to <out>."""
import pya, json, collections
LAY = {'Metal1': (34, 0), 'Via1': (35, 0), 'Metal2': (36, 0), 'Via2': (38, 0), 'Metal3': (42, 0), 'Via3': (40, 0),
       'Metal4': (46, 0), 'Via4': (41, 0), 'Metal5': (81, 0)}
g = globals()
CONTAINERS = ('retained_provider_ring',)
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
json.dump(dict(inp=g['inp'], openings=len(ops), violations=len(viol), by_cell_layer={f'{c}/{l}': n for (c, l), n in cnt.items()},
               items=viol[:500]), open(g['out'], 'w'), indent=1)
print(f'{len(ops)} openings, {len(viol)} foreign shapes under openings')
for (c, l), n in cnt.most_common(20): print(f'  {n:5d} {c:28s} {l}')
print('PAD KEEPOUT', 'PASS' if not viol else 'FAIL')
