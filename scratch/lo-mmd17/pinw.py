import klayout.db as db, sys
l=db.Layout(); l.read(sys.argv[1]); t=l.top_cell(); dbu=l.dbu
m5=l.find_layer(81,0); 
for li in l.layer_indexes():
    i=l.get_info(li)
    if i.datatype!=10: continue
    for s in t.shapes(li).each():
        if s.is_text() and s.text.string in ('VDD','VSS'):
            p=db.Point(s.text.x,s.text.y); dl=l.find_layer(i.layer,0)
            R=db.Region(t.begin_shapes_rec(dl)).merged()
            for poly in R.each():
                if poly.inside(p) or poly.bbox().contains(p):
                    b=poly.bbox(); print(s.text.string,'layer',i.layer,'bbox um',b.left*dbu,b.bottom*dbu,b.right*dbu,b.top*dbu)
