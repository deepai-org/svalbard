import klayout.db as db, sys
base, eco, out = sys.argv[1:4]
ly = db.Layout(); ly.read(base); top = ly.top_cell()
le = db.Layout(); le.read(eco); et = le.top_cell(); et.flatten(True)
n = 0
for li in le.layer_indexes():
    inf = le.get_info(li); dst = ly.layer(inf.layer, inf.datatype)
    for s in et.shapes(li).each():
        if s.is_text(): continue
        top.shapes(dst).insert(s.polygon.transformed(db.ICplxTrans(le.dbu/ly.dbu)) if s.is_polygon() or s.is_box() or s.is_path() else s); n += 1
print('merged shapes', n, 'eco top', et.name, 'bbox', top.dbbox())
ly.write(out)
