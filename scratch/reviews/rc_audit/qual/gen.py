"""Qualification-suite GDS (KLayout): GF180 layers. Each structure is its own cell with text labels A/B at the ends."""
import klayout.db as db, json, sys
L = dict(M1=(34, 0), M2=(36, 0), M3=(42, 0), M4=(46, 0), M5=(81, 0), V1=(35, 0), V2=(38, 0), V3=(40, 0), V4=(41, 0))
LBL = dict(M1=(34, 10), M2=(36, 10), M3=(42, 10), M4=(46, 10), M5=(81, 10))
ly = db.Layout(); ly.dbu = 0.001
li = {k: ly.layer(*v) for k, v in L.items()}; ll = {k: ly.layer(*v) for k, v in LBL.items()}
um = lambda x: int(round(x * 1000))
cases = []
def box(c, lay, x0, y0, x1, y1): c.shapes(li[lay]).insert(db.Box(um(x0), um(y0), um(x1), um(y1)))
def lab(c, lay, name, x, y): c.shapes(ll[lay]).insert(db.Text(name, um(x), um(y)))
def wire(name, m, l, w):
    c = ly.create_cell(name); box(c, m, 0, 0, l, w); lab(c, m, 'A', 0.1, w / 2); lab(c, m, 'B', l - 0.1, w / 2)
    cases.append(dict(cell=name, kind='wire', metal=m, L=l, W=w)); return c
for m in ('M1', 'M2', 'M3', 'M4', 'M5'):
    for w in (0.5, 2.0):
        wire(f'w_{m}_{str(w).replace(".", "p")}', m, 100.0, w)
# vias: M_low pad -- n x n cuts -- M_high pad; cut 0.26, pitch 0.52 (V1..V4); enclosure 0.1
VIA = [('M1', 'V1', 'M2'), ('M2', 'V2', 'M3'), ('M3', 'V3', 'M4'), ('M4', 'V4', 'M5')]
def via_cell(name, stack, n):
    c = ly.create_cell(name); s = 0.26; p = 0.52; sz = (n - 1) * p + s + 0.4
    for lo, v, hi in stack:
        box(c, lo, -10 if lo == stack[0][0] else 0, 0, sz, sz)
        for i in range(n):
            for j in range(n):
                box(c, v, 0.2 + i * p, 0.2 + j * p, 0.2 + i * p + s, 0.2 + j * p + s)
    box(c, stack[-1][2], 0, 0, sz + 10, sz)
    lab(c, stack[0][0], 'A', -9.9, sz / 2); lab(c, stack[-1][2], 'B', sz + 9.9, sz / 2)
    cases.append(dict(cell=name, kind='via', stack=[v for _, v, _ in stack], n=n * n, lead_lo=(stack[0][0], 10.0, sz), lead_hi=(stack[-1][2], 10.0, sz)))
for n in (1, 2, 4):
    via_cell(f'v1_{n}x{n}', VIA[:1], n)
    via_cell(f'stack_{n}x{n}', VIA, n)
# branched rail: trunk M2 100 x 2, three taps M2 20 x 1 at x=25/50/75, labels A (trunk end) T1..T3 (tap ends)
c = ly.create_cell('branch'); box(c, 'M2', 0, 0, 100, 2)
for k, x in enumerate((25, 50, 75), 1):
    box(c, 'M2', x - 0.5, 2, x + 0.5, 22); lab(c, 'M2', f'T{k}', x, 21.9)
lab(c, 'M2', 'A', 0.1, 1); cases.append(dict(cell='branch', kind='branch'))
# rotated and hierarchical copies
top = ly.create_cell('qual_top')
x = 0
names = [cs['cell'] for cs in cases]
for k, n in enumerate(names):
    top.insert(db.CellInstArray(ly.cell(n).cell_index(), db.Trans(0, False, um(0), um(k * 40))))
json.dump(cases, open('cases.json', 'w'), indent=1)
# rotated copy (R90) and hierarchy (wire inside a sub-cell inside a cell)
r = ly.create_cell('w_M2_2p0_r90'); r.insert(db.CellInstArray(ly.cell('w_M2_2p0').cell_index(), db.Trans(1, False, 0, 0)))
h1 = ly.create_cell('w_M3_0p5_h1'); h2 = ly.create_cell('w_M3_0p5_h2')
h1.insert(db.CellInstArray(ly.cell('w_M3_0p5').cell_index(), db.Trans(0, False, um(3), um(5))))
h2.insert(db.CellInstArray(h1.cell_index(), db.Trans(2, True, um(7), um(1))))
ly.write('qual.gds')
print(len(cases), 'structures')
