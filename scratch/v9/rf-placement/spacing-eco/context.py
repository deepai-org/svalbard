import klayout.db as k,sys
tag=sys.argv[1]
old=k.Layout();old.read('base.gds')
new=k.Layout();new.read(tag+'.gds')
layers=[34,35,36,38,42,40,46,41,81]
mask=k.Region()
def geom(l,n):return k.Region(l.top_cell().begin_shapes_rec(l.layer(n,0)))
for n in layers:mask+=geom(old,n)^geom(new,n)
mask=mask.sized(5000).merged()
print(mask.count(),mask.area()/1e6,flush=True)
base=k.Layout();base.read('/base/placed.gds')
out=k.Layout();out.dbu=.001;c=out.create_cell('pt_top_wiring')
for n in layers:
 idx=base.layer(n,0)
 shapes=geom(new,n)&mask
 for poly in mask.each():
  shapes+=k.Region(base.cell('pt_chip_top').begin_shapes_rec_overlapping(idx,poly.bbox()))&k.Region(poly)
 c.shapes(out.layer(n,0)).insert(shapes.merged())
 print(n,shapes.count(),flush=True)
c.shapes(out.layer(999,0)).insert(mask.sized(-3500))
out.write(tag+'ctx.gds')
