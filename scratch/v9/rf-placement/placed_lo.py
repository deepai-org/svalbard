"""Measure both spiral centres in the placed RF GDS and compare to the actual RF pad openings."""
import argparse
import hashlib
import json
from pathlib import Path
import klayout.db as db

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('gds',type=Path)
p.add_argument('pads',type=Path)
args=p.parse_args()
ly=db.Layout()
ly.read(str(args.gds))
top=ly.cell('pt_chip_top')
osc,=[i for i in top.each_inst() if i.cell.name=='pt_lc_qvco5']
spirals=[osc.trans*i.trans*db.Point(0,0) for i in osc.cell.each_inst() if i.cell.name.startswith('pt_spiral_ind')]
if len(spirals)!=2: raise ValueError(f'Expected two spirals; saw {len(spirals)}')
# RF pad opening geometry is at fixed provider sites, on layer 37/0.
layer=ly.find_layer(37,0)
pads=json.loads(args.pads.read_text())['pads']
centres={}
for name in ['pad_rf_tx','pad_rf_rx']:
    bbox=pads[name]['bbox']
    win=db.Box(0,round(bbox[1]/ly.dbu),round(120/ly.dbu),round(bbox[3]/ly.dbu))
    region=db.Region(top.begin_shapes_rec_overlapping(layer,win))&db.Region(win)
    opening=[poly.bbox() for poly in region.each_merged() if abs(poly.bbox().center().x*ly.dbu-58)<1]
    if len(opening)!=2:raise ValueError(f'{name}: expected two openings; saw {len(opening)}')
    centres[name]=sorted(b.center().y*ly.dbu for b in opening)
with args.gds.open('rb') as f: sha=hashlib.file_digest(f,'sha256').hexdigest()
rows=[dict(x_um=s.x*ly.dbu,y_um=s.y*ly.dbu,nearest_opening_dy_um=min(abs(s.y*ly.dbu-y) for ys in centres.values() for y in ys)) for s in spirals]
print(json.dumps(dict(gds_sha256=sha,pad_opening_y_um=centres,spirals=rows,lo01_geometry_pass=all(s['x_um']>=1700 and s['nearest_opening_dy_um']>=1000 for s in rows)),indent=2))
