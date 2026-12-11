import json
import klayout.db as db
box=db.Box(1600000,1697000,1655000,1708000)
clip=db.Region()
for x,end_y in [(1610000,1701280),(1653680,1700160),(1613920,1706320),(1602160,1701280)]:
    clip.insert(db.Box(x-1200,1698480-1200,x+1200,end_y+1200))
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
