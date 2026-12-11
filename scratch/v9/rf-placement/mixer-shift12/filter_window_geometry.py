import json
import klayout.db as db
box=db.Box(1554000,1565000,2000000,1630000)
clip=db.Region(box)
def geometry(filename):
    layout=db.Layout()
    layout.read(filename)
    assert layout.dbu==0.001
    top=layout.cell('pt_chip_top')
    return {str(n): (db.Region(top.begin_shapes_rec_overlapping(layout.layer(n,0),box)) & clip).merged() for n in (34,35,36,38,42,40,46,41,81)}
old=geometry('/old/placed.gds')
new=geometry('/new/placed.gds')
stream=geometry('/new/preroute/pt_chip_top.gds')
print(json.dumps({n:{'placement_xor_um2':(old[n]^new[n]).area()/1e6,'fixed_metal_added_um2':(stream[n]-new[n]).area()/1e6} for n in old}, indent=2))
