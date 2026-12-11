import json
import klayout.db as db
from pathlib import Path
paths=json.loads(Path('/work/paths.json').read_text())
roi=db.Region()
for path in paths:
 for (_,x,y),(_,u,v) in zip(path,path[1:]):
  roi.insert(db.Box(round(1000*min(x,u))-8000,round(1000*min(y,v))-8000,round(1000*max(x,u))+8000,round(1000*max(y,v))+8000))
roi.merge()
for tag,src in [('before','/before'),('after','/candidate')]:
 ly=db.Layout(); ly.read(src+'/preroute/pt_chip_top.gds');assert ly.dbu==.001
 top=ly.cell('pt_chip_top');out=db.Layout();out.dbu=ly.dbu;cell=out.create_cell('mixer_rail_window')
 for num in (34,35,36,37,38,40,41,42,46,75,81):
  li=ly.find_layer(num,0)
  if li is None:continue
  metal=db.Region(top.begin_shapes_rec_overlapping(li,roi.bbox())) & roi
  if not metal.is_empty():cell.shapes(out.layer(num,0)).insert(metal)
 out.write('/work/'+tag+'-window.gds')
