"""Check fill-exclusion coverage around the physical RF LO terminal landings."""
import argparse
import json
import re
from pathlib import Path
import klayout.db as db

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('gds',type=Path)
p.add_argument('landings',type=Path)
p.add_argument('out',type=Path)
p.add_argument('--filled',action='store_true',help='require nonempty dummy metal on all five layers and check it against the landing halos')
p.add_argument('--corrected-placement',type=Path,help='write a placement GDS with any missing marker polygons')
a=p.parse_args()
layout=db.Layout()
layout.read(str(a.gds))
assert layout.dbu==.001
top=layout.top_cell()
marker=db.Region(top.begin_shapes_rec(layout.layer(152,5))).merged()
dummy={}
if a.filled:
    for metal in (34,36,42,46,81):
        dummy[metal]=db.Region(top.begin_shapes_rec(layout.layer(metal,4)))
        if dummy[metal].is_empty():raise ValueError(f'No fill found on GDS metal layer {metal}')
report={}
patch=db.Region()
for net,lines in json.loads(a.landings.read_text()).items():
    if not net.startswith('LO_'):continue
    shape=db.Region()
    for line in lines:
        m=re.fullmatch(r'\s*NEW Metal([345]) TAPER \( (\d+) (\d+) \) \( (\d+) (\d+) \)',line)
        if not m:raise ValueError(line)
        layer,x,y,u,v=map(int,m.groups())
        half=220 if layer==5 else 140
        shape.insert(db.Box(min(x,u)-half,min(y,v)-half,max(x,u)+half,max(y,v)+half))
    halo=shape.merged().sized(1200)
    missing=halo-marker
    patch+=missing
    report[net]=dict(area_um2=halo.area()/1e6,missing_um2=missing.area()/1e6,
                     boxes_nm=[[b.left,b.bottom,b.right,b.top] for poly in missing.each() for b in [poly.bbox()]])
    if a.filled:
        report[net]['dummy_overlap_um2']={str(k):(halo & d).area()/1e6 for k,d in dummy.items()}
a.out.write_text(json.dumps(report,indent=2)+'\n')
if a.corrected_placement:
    if a.corrected_placement.exists():raise FileExistsError(a.corrected_placement)
    cell=layout.cell('pt_pdn')
    instances=[i for i in top.each_inst() if i.cell==cell]
    if len(instances)!=1 or instances[0].trans!=db.Trans():raise ValueError('Unexpected PDN transform')
    layer=layout.layer(152,5)
    for poly in patch.merged().each():cell.shapes(layer).insert(poly)
    layout.write(str(a.corrected_placement))
    raise SystemExit(0)
raise SystemExit(any(v['missing_um2'] or any(v.get('dummy_overlap_um2',{}).values()) for v in report.values()))
