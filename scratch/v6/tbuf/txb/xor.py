import klayout.db as db, sys
def load(p):
    ly=db.Layout(); ly.read(p); return ly, ly.top_cell()
a,ta=load(A); b,tb=load(B)
keys=set((i.layer,i.datatype) for i in [a.get_info(l) for l in a.layer_indexes()])|set((i.layer,i.datatype) for i in [b.get_info(l) for l in b.layer_indexes()])
for k in sorted(keys):
    ra=db.Region(ta.begin_shapes_rec(a.layer(*k))) ; rb=db.Region(tb.begin_shapes_rec(b.layer(*k)))
    x=(ra^rb).merged()
    if not x.is_empty(): print(k, x.count(), x.bbox().to_dtype(0.001), round(x.area()*1e-6,3))
print('done')
