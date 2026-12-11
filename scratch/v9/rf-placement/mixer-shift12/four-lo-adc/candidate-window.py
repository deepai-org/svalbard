from pathlib import Path
import klayout.db as db
for tag,filename in [('after','/candidate/preroute/pt_chip_top.gds')]:
    layout=db.Layout()
    layout.read(filename)
    assert layout.dbu==.001
    box=db.Box(1878910, 828700, 3287515, 2111475)
    clip=db.Region(box)
    out=db.Layout()
    out.dbu=layout.dbu
    cell=out.create_cell('mixer_rail_window')
    for layer in layout.layer_indexes():
        metal=db.Region(layout.cell('pt_chip_top').begin_shapes_rec_overlapping(layer,box)) & clip
        if not metal.is_empty(): cell.shapes(out.layer(layout.get_info(layer))).insert(metal)
    out.write(f'/work/{tag}-window.gds')
