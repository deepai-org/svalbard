import klayout.db as db
ly=db.Layout(); ly.read('w/cand.gds'); t=ly.top_cell()
t.shapes(ly.layer(34,0)).insert(db.DBox(20,420,20.1,425)); t.shapes(ly.layer(36,0)).insert(db.DBox(25,420,25.1,425))
ly.write('w/neg_drc.gds')
