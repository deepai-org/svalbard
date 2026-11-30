import klayout.db as db, sys
l=db.Layout(); l.read(sys.argv[1]); t=l.top_cell()
for li in l.layer_indexes():
    for s in t.shapes(li).each():
        if s.is_text(): print(l.get_info(li), s.text.string, s.text.x*l.dbu, s.text.y*l.dbu)
