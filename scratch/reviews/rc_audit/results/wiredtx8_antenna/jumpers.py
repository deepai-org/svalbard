import klayout.db as db, json
ly = db.Layout(); ly.read('/w/in.gds'); top = ly.cell('pt_wiredtx8'); dbu = ly.dbu; um = lambda v: int(round(v / dbu))
M4, V4, M5 = ly.layer(46, 0), ly.layer(41, 0), ly.layer(81, 0)
tracks = [(321.25,285.76,570.9,286.16),(355.75,286.48,570.9,286.88),(390.25,287.2,570.9,287.6),(424.75,287.92,570.9,288.32),(289.1,292.24,570.9,292.64)]
m5 = db.Region(top.begin_shapes_rec(M5)).merged(); m4all = db.Region(top.begin_shapes_rec(M4)).merged()
rep = []
for (x0, y0, x1, y1) in tracks:
    box = db.Box(um(x0), um(y0), um(x1), um(y1)); yc = (y0 + y1) / 2
    done = False
    for off in [3 + 0.5 * i for i in range(120)]:
        gx0, gx1 = x0 + off, x0 + off + 0.6; a, b = gx0 - 0.3, gx1 + 0.3
        gap = db.Box(um(gx0), um(y0), um(gx1), um(y1)); g = db.Region(gap)
        bridge = db.Box(um(a - 0.25), um(yc - 0.22), um(b + 0.25), um(yc + 0.22))
        if not (db.Region(bridge).sized(um(0.5)) & m5).is_empty(): continue
        if not (g & (m4all - db.Region(box))).is_empty(): continue
        # owner of the M4 at the gap: must be one cell, placed once
        it = top.begin_shapes_rec_touching(M4, gap); owners = set()
        while not it.at_end():
            owners.add((it.cell_index(), str(it.trans()))); it.next()
        if len(owners) != 1: continue
        ci, _ = owners.pop(); owner = ly.cell(ci)
        it = top.begin_shapes_rec_touching(M4, gap); tr = it.trans()
        nplace = sum(1 for _ in ly.cell(ci).each_parent_inst()) if ci != top.cell_index() else 1
        if ci != top.cell_index() and (nplace != 1 or ly.cell(ci).child_instances() < 0): pass
        if ci != top.cell_index():
            parents = list(ly.cell(ci).each_parent_inst())
            if len(parents) != 1 or parents[0].inst().size() != 1 or parents[0].parent_cell_index() != top.cell_index(): continue
        inv = tr.inverted()
        lg = gap.transformed(inv)
        for sh in list(owner.shapes(M4).each_overlapping(lg)):
            r = db.Region(sh.polygon) - db.Region(lg); sh.delete()
            for q in r.each(): owner.shapes(M4).insert(q)
        for vx in (a, b):
            owner.shapes(V4).insert(db.Box(um(vx - 0.13), um(yc - 0.13), um(vx + 0.13), um(yc + 0.13)).transformed(inv))
        owner.shapes(M5).insert(bridge.transformed(inv)); m5 += db.Region(bridge)
        rep.append(dict(track=[x0, y0], ok=True, cell=owner.name, gap=[round(gx0, 2), round(gx1, 2)])); done = True; break
    if not done: rep.append(dict(track=[x0, y0], ok=False))
ly.write('/w/out.gds'); print(json.dumps(rep))
