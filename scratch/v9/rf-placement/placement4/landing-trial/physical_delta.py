import json
import klayout.db as db

def read(path):
    layout=db.Layout()
    layout.read(path)
    assert layout.dbu==.001
    return layout

base=read('/base/preroute/pt_chip_top.gds')
trial=read('/run/preroute/pt_chip_top.gds')
out={}
for layer in (34,35,36,38,42,40,46,41,81):
    i,j=base.layer(layer,0),trial.layer(layer,0)
    before=db.Region(base.cell('pt_top_wiring').begin_shapes_rec(i))
    after=db.Region(trial.cell('pt_top_wiring').begin_shapes_rec(j))
    added,removed=after-before,before-after
    physical=db.Region()
    for poly in added.each():
        box=poly.bbox()
        orig=db.Region(base.cell('pt_chip_top').begin_shapes_rec_touching(i,box))
        physical+=db.Region(poly)-orig
    out[layer]=dict(wiring_added_um2=added.area()*1e-6,wiring_removed_um2=removed.area()*1e-6,
                    chip_metal_added_um2=physical.merged().area()*1e-6)
print(json.dumps(out,indent=2))
