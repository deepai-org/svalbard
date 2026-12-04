# K3 helper (KLayout -r): write each pad master of the chip GDS (with its sub-hierarchy) to split/<cell>.gds
import klayout.db as db, os, re
ly = db.Layout(); ly.read(gds); top = ly.top_cell()
want = [c for c in cells.split(',') if c] if cells else None
names = set()
for ci in top.each_child_cell():
    c = ly.cell(ci)
    kids = [c] + ([ly.cell(k) for k in c.each_child_cell()] if c.name == 'retained_provider_ring' else [])
    for k in kids:
        n = k.name
        if re.match(r'(gf180mcu_fd_io__(?!fill|cor)|selected_host_output|pad_|atb_pad$)', n): names.add(n)
if want: names = set(want)
os.makedirs('split', exist_ok=True)
def save(cell, fname, newname):
    lo = db.Layout(); lo.dbu = ly.dbu
    nc = lo.create_cell(newname); nc.copy_tree(cell)
    lo.write(fname)
for n in sorted(names):
    safe = n.replace('$', '_')
    save(ly.cell(n), f'split/{safe}.gds', safe)
if neg == '1':
    # seeded defect: a 03v3 nfet (COMP + Poly2 gate, Nplus, no Dualgate) whose drain diffusion is strapped by contact+Metal1
    # to a Metal1 stub that is joined by Via1..Via4 to Metal5 under the PAD label of the first bi_24t master
    b = sorted(n for n in names if 'bi_24t' in n)[0]
    lo = db.Layout(); lo.dbu = ly.dbu; nc = lo.create_cell('neg_oxide'); nc.copy_tree(ly.cell(b))
    L = lambda l, d: lo.layer(l, d); u = lambda v: int(round(v / lo.dbu))
    # PAD metal: the Metal5 label PAD of the cell (or the Pad opening centre)
    px = py = None
    for li in lo.layer_indexes():
        for s in nc.shapes(li).each():
            if s.is_text() and s.text.string == 'PAD': px, py = s.text.x * lo.dbu, s.text.y * lo.dbu
    if px is None:
        bb = nc.dbbox(); px, py = bb.center().x, bb.top - 40
    x0, y0 = px, py
    box = lambda l, d, a, b_, c, e: nc.shapes(L(l, d)).insert(db.Box(u(x0 + a), u(y0 + b_), u(x0 + c), u(y0 + e)))
    box(22, 0, -3, -1, 3, 1)        # COMP
    box(30, 0, -0.25, -2, 0.25, 2)  # Poly2 gate L=0.5
    box(32, 0, -4, -2, 4, 2)        # Nplus
    for xx in (-2, 2): box(33, 0, xx - 0.11, -0.11, xx + 0.11, 0.11)   # contacts
    box(34, 0, -2.5, -0.5, 2.5, 0.5) if False else box(34, 0, 1.6, -0.5, 2.4, 0.5)
    for l in (35, 38, 40, 41): box(l, 0, 1.87, -0.13, 2.13, 0.13)
    for l in (36, 42, 46, 81): box(l, 0, 1.5, -0.6, 2.5, 0.6)
    box(34, 0, -2.4, -0.5, -1.6, 0.5)
    lo.write('split/neg_oxide.gds')
