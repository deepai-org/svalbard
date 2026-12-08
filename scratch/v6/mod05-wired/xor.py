import klayout.db as db, sys, json
a,b=sys.argv[1],sys.argv[2]
la=db.Layout(); la.read(a); lb=db.Layout(); lb.read(b)
ta,tb=la.top_cells(),lb.top_cells()
ta=max(ta,key=lambda c:c.bbox().area()); tb=max(tb,key=lambda c:c.bbox().area())
keys=set((i.layer,i.datatype) for i in la.layer_infos())|set((i.layer,i.datatype) for i in lb.layer_infos())
out={}
for L,D in sorted(keys):
    ia=la.find_layer(L,D); ib=lb.find_layer(L,D)
    ra=db.Region(ta.begin_shapes_rec(ia)) if ia is not None else db.Region()
    rb=db.Region(tb.begin_shapes_rec(ib)) if ib is not None else db.Region()
    x=(ra^rb).merged()
    if not x.is_empty(): out[f'{L}/{D}']=dict(polys=x.count(),area_um2=round(x.area()*la.dbu**2,3))
print(json.dumps(dict(top_old=ta.name,top_new=tb.name,diff=out)))
