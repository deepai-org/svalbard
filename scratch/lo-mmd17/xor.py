import klayout.db as db, sys
a=db.Layout(); a.read(sys.argv[1]); b=db.Layout(); b.read(sys.argv[2]); n=0
for li in a.layer_indexes():
    info=a.get_info(li); lb=b.find_layer(info)
    ra=db.Region(a.top_cell().begin_shapes_rec(li)); rb=db.Region(b.top_cell().begin_shapes_rec(lb)) if lb is not None else db.Region()
    x=(ra^rb); n+=x.count()
print('xor shapes',n, a.top_cell().bbox(), b.top_cell().bbox())
