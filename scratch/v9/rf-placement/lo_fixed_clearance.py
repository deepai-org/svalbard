"""Compare streamed LO signal/shield metal with other drawn RF critical routes."""
import argparse
import hashlib
import json
from pathlib import Path
import klayout.db as db

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('lo_gds',type=Path)
parser.add_argument('paths',type=Path,nargs='+')
args=parser.parse_args()
layout=db.Layout()
layout.read(str(args.lo_gds))
if layout.dbu!=.001:raise ValueError('expected nanometer units')
layers={'Metal2':36,'Metal3':42,'Metal4':46,'Metal5':81}
lo={k:db.Region(layout.top_cell().begin_shapes_rec(layout.layer(v,0))).merged() for k,v in layers.items()}
hits=[]
for file in args.paths:
    route=json.loads(file.read_text())
    for i,(p,q) in enumerate(zip(route['path'],route['path'][1:])):
        a,x,y=p;b,u,v=q
        x,y,u,v=[round(t*1000) for t in (x,y,u,v)]
        for layer in {a,b}:
            if a!=b:half=450
            elif i in route.get('taper_steps',[]):half=220 if layer=='Metal5' else 140
            else:half=round(route['width_um'][int(layer[-1])-3]*500)
            metal=db.Region(db.Box(min(x,u)-half,min(y,v)-half,max(x,u)+half,max(y,v)+half))
            near=metal.sized(1200) & lo[layer]
            if not near.is_empty():
                short=metal & lo[layer]
                hits.append(dict(net=route['net'],file=file.name,segment=i,layer=layer,
                                 overlap_um2=short.area()/1e6,clearance_region_nm=str(near.bbox())))
print(json.dumps(dict(lo_sha256=hashlib.sha256(args.lo_gds.read_bytes()).hexdigest(),
                      checked_paths=len(args.paths),findings=hits),indent=2))
raise SystemExit(bool(hits))
