# KLayout: add top-level fill keep-out markers over the instances a set of keepouts.json names.
#   kl.sh fill/keepout.py -rd inp=chip/pt_chip_top.gds -rd out=fill/<tag>_ko.gds -rd kset=must|rf|analog|none|allblocks
# allblocks = every block instance that is not the digital macro or a pad (upper bound of what could be excluded).
# PMNDMY / IND_MK: one box per instance (outline + margin_um). NDMY (stops dummy COMP, exempts DCF.1a): main-deck DE.3
# allows no NDMY polygon >= 15000 um2 with an edge > 80 um and DE.4 wants >= 20 um between NDMY polygons, so the merged
# NDMY boxes are cut on a die grid (pitch TP, tile TP-20): each grid cell gets the bounding box of the protected area in
# it. The 20 um lanes between tiles get dummy COMP from the fill script; strip_fill.py removes it afterwards (a 20 um
# lane is not a DCF.1a window). Tiles keep 20 um from the NDMY already in the layout (a block's own NDMY covers its area); all NDMY is checked
# here against DE.2/3/4.
# Writes <out>.json: protected boxes (um) for strip_fill.py and the post-fill assertion.
import json
import klayout.db as db
man = json.load(open('/run/chip/manifest.json'))
rows = json.load(open('/so/fill/keepouts.json'))['rows']
LAY = {'PMNDMY': (152, 5), 'NDMY': (111, 5), 'IND_MK': (151, 5)}
TP, GAP, MIN = 120.0, 20.0, 10.0   # tile <= 100 x 100 um = 10000 um2 < 15000; MIN: least tile depth (fill strip margin)
ly = db.Layout(); ly.read('/run/'+inp)
top = ly.top_cell()
um = lambda v: int(round(v*1000))
area = 0.0; n = 0; reg = db.Region(); named = []; boxes = []; nd = db.Region(); ind = db.Region()
for i in man['instances']:
    m = i['master']
    if kset == 'allblocks':
        r = None if (m == 'pt_digital_macro' or i['name'].startswith('pad_') or i['kind'] == 'reserve') else dict(layers=['PMNDMY'], margin_um=0)
    else:
        r = next((r for r in rows if r['master'] == m and kset in r['sets']), None)
    if not r or not i.get('bbox'): continue
    b = i['bbox']; g = r['margin_um']
    box = db.Box(um(b[0]-g), um(b[1]-g), um(b[2]+g), um(b[3]+g))
    for l in r['layers']:
        if l == 'NDMY':
            if kset == 'analog': nd.insert(box)   # NDMY tiles + strip: release set analog only (pt_rf stays on v1 set rf)
        else: top.shapes(ly.layer(*LAY[l])).insert(box)
        if l == 'IND_MK': ind.insert(box)
    reg.insert(box); n += 1; named.append(i['name']); boxes.append([i['name'], m] + [v/1000 for v in (box.left, box.bottom, box.right, box.top)])
nd = (nd - ind).merged()        # IND_MK already stops dummy COMP and exempts DCF.1a
own = db.Region(top.begin_shapes_rec(ly.layer(*LAY['NDMY']))).merged()   # NDMY the blocks/pads already carry
own_cd = db.Region(top.begin_shapes_rec(ly.layer(22, 4))).merged()       # pre-existing COMP_dummy (e.g. pt_wiredtx8_dcomp): DCF.11a >= 3.5 um to NDMY
ex = (own.sized(um(GAP)) | own_cd.sized(um(10)).sized(-um(10)).sized(um(3.6))).merged()
tiles = db.Region()
if not nd.is_empty():
    bb = nd.bbox(); p = um(TP); t = um(TP - GAP)
    for gx in range(bb.left // p - 1, bb.right // p + 2):
        for gy in range(bb.bottom // p - 1, bb.top // p + 2):
            cell = db.Box(gx*p, gy*p, gx*p + t, gy*p + t)
            near = nd & db.Region(cell.enlarged(um(GAP), um(GAP)))
            if near.is_empty(): continue
            nb = near.bbox()      # clamp into the cell, at least MIN deep: the tile reaches the lane edge wherever the area
            def span(lo, hi, c0, c1):   # continues or ends in the lane, so a lane plus the strip margin is never > 20 um wide
                lo, hi = max(lo, c0), min(hi, c1)
                if hi - lo < um(MIN):
                    lo = c0 if hi <= c0 + um(MIN) else (c1 - um(MIN) if lo >= c1 - um(MIN) else lo); hi = lo + um(MIN)
                return lo, hi
            x0, x1 = span(nb.left, nb.right, cell.left, cell.right); y0, y1 = span(nb.bottom, nb.top, cell.bottom, cell.top)
            tb = db.Box(x0, y0, x1, y1)
            r = (db.Region(tb) - ex).sized(-500).sized(500)   # keep DE.4 to layout NDMY & DCF.11a to prefilled COMP_dummy
            if r.count() > 1:
                best = max(r.each(), key=lambda p: p.area()); r = db.Region(best)
            tiles.insert(r)
    for s in tiles.each(): top.shapes(ly.layer(*LAY['NDMY'])).insert(s)
# DE self-check on the whole NDMY layer (layout's own + tiles), as dummy_exclude.rb evaluates it
allnd = db.Region(top.begin_shapes_rec(ly.layer(*LAY['NDMY']))).merged()
de3 = [p for p in allnd.each() if p.area() >= um(1)*um(15000) and any(e.length() > um(80) for e in p.each_edge())]
de4 = allnd.space_check(um(20)).count()
de2 = allnd.width_check(um(0.8)).count()
dcf11a = own_cd.separation_check(allnd, um(3.5)).count()
print(f'NDMY tiles {tiles.count()}, layout NDMY polygons {allnd.count()}: DE.2 {de2} DE.3 {len(de3)} DE.4 {de4} DCF.11a {dcf11a}')
if de2 or de3 or de4 or dcf11a: raise SystemExit('NDMY keep-out violates DE.2/DE.3/DE.4/DCF.11a')
ly.write('/run/'+out)
json.dump(dict(kset=kset, instances=named, boxes=boxes, area_mm2=reg.merged().area()*1e-12, ndmy_tiles=tiles.count()),
          open('/run/'+out.replace('.gds', '.json'), 'w'), indent=0)
print(f'keep-out set {kset}: {n} instances, {reg.merged().area()*1e-12:.3f} mm2 -> {out}')
