"""Move the diode under the added LO shield to the nearest free local site."""
import json
from pathlib import Path
import sys
import klayout.db as db

base, out = map(Path, sys.argv[1:])
layout = db.Layout()
layout.read(str(base/'placed.gds'))
assert layout.dbu == .001
top = layout.cell('pt_chip_top')
place = json.loads((base/'place.json').read_text())
d = place['antenna_diodes'][402]
assert d['net'] == 'c_lo_mmd_n[2]' and d['size']==[9.42,7.8]
xy = [round(v*1000) for v in d['at']]
matches = [i for i in top.each_inst() if i.cell.name=='pt_antdiode' and [i.trans.disp.x,i.trans.disp.y]==xy]
assert len(matches)==1
inst=matches[0]
box=inst.bbox()
win=box.enlarged(400000,400000)
blocked=db.Region()
for it in top.each_inst():
    if it==inst or not it.bbox().overlaps(win): continue
    if it.cell.name in ('pt_pdn','pt_island_bar','pt_direct_land','retained_provider_ring','sealring'):
        assert it.trans==db.Trans()
        for layer in (34,35,36,38,42,40,46,41,81,75):
            metal=db.Region(it.cell.begin_shapes_rec_touching(layout.layer(layer,0),win))
            blocked+=metal.sized(600)
    else:
        blocked.insert(it.bbox().enlarged(1500,1500))
# Protect custom routing and receiver access, as well as all placement blockages.
stream=db.Layout();stream.read(str(base/'preroute/pt_chip_top.gds'))
wiring=stream.cell('pt_top_wiring')
for layer in (34,35,36,38,42,40,46,41,81):
    blocked+=db.Region(wiring.begin_shapes_rec_touching(stream.layer(layer,0),win)).sized(600)
import re
design=(base/'design.def').read_text()
blocks=design.split('\nBLOCKAGES ',1)[1].split('END BLOCKAGES',1)[0]
for rect in re.findall(r'RECT \( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \)',blocks):
    b=db.Box(*map(int,rect))
    if b.overlaps(win):blocked.insert(b.enlarged(2000,2000))
free=(db.Region(win)-blocked).merged().sized(-(box.width()//2+1100),-(box.height()//2+1100))
c=box.center()
options=[]
for poly in free.each():
    for pt in poly.each_point_hull():
        q=db.Point(round(pt.x/10)*10,round(pt.y/10)*10)
        b=box.moved(q-c)
        if (blocked & db.Region(b.enlarged(1000,1000))).is_empty():
            options.append((abs(q.x-c.x)+abs(q.y-c.y),q.x,q.y))
if not options:raise ValueError('No legal local site')
_,x,y=min(options)
delta=db.Vector(x-c.x,y-c.y)
new=inst.trans.disp+delta
inst.transform(db.Trans(delta))
old_entry=f'- antd_402 pt_antdiode + FIXED ( {xy[0]} {xy[1]} ) N ;'
assert design.count(old_entry)==1
(out/'design.def').write_text(design.replace(old_entry,f'- antd_402 pt_antdiode + FIXED ( {new.x} {new.y} ) N ;'))
d['at']=[new.x/1000,new.y/1000]
(out/'place.json').write_text(json.dumps(place,indent=0)+'\n')
layout.write(str(out/'placed.gds'))
print(json.dumps(dict(instance='antd_402',net=d['net'],old_um=[v/1000 for v in xy],new_um=d['at'],delta_um=[delta.x/1000,delta.y/1000]),indent=2))
