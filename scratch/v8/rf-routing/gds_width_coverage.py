import argparse
import json
from pathlib import Path

import klayout.db as db

parser=argparse.ArgumentParser(description='Check DEF segment width rectangles against streamed GDS metal.')
parser.add_argument('gds',type=Path)
parser.add_argument('centerlines',type=Path,help='JSON object mapping net names to route_rc_gate.parse_def segs lists')
args=parser.parse_args()
shapes=json.loads(args.centerlines.read_text())
layout=db.Layout()
layout.read(str(args.gds))
wiring=layout.cell('pt_top_wiring')
assert wiring is not None
scale=1/(1000*layout.dbu)
layer_num={'Metal1':34,'Metal2':36,'Metal3':42,'Metal4':46,'Metal5':81}
result={}
for name,segs in shapes.items():
    failed=[]
    mid_exact=mid_wider=0
    for layer,a,b,width in segs:
        x,y=(round(c*scale) for c in a)
        u,v=(round(c*scale) for c in b)
        h=round(width/(2*layout.dbu))
        horizontal=y==v
        if (x,y)==(u,v):continue
        assert horizontal or x==u
        strip=(db.Box(min(x,u),y-h,max(x,u),y+h) if horizontal
               else db.Box(x-h,min(y,v),x+h,max(y,v)))
        li=layout.find_layer(layer_num[layer],0)
        metal=db.Region(wiring.begin_shapes_rec_overlapping(li,strip))
        missing=(db.Region(strip)-metal).area()
        if missing:
            failed.append(dict(layer=layer,a=a,b=b,def_width_um=width,missing_um2=missing*layout.dbu**2))
        cx,cy=(x+u)//2,(y+v)//2
        probe=(db.Box(cx,cy-h-1,cx+1,cy+h+1) if horizontal
               else db.Box(cx-h-1,cy,cx+h+1,cy+1))
        area=(db.Region(wiring.begin_shapes_rec_overlapping(li,probe))&db.Region(probe)).area()
        if area==2*h: mid_exact+=1
        elif area>2*h: mid_wider+=1
    result[name]={'segments':len(segs),'midpoint_exact_width':mid_exact,'midpoint_wider':mid_wider,'strip_coverage_gaps':failed}
print(json.dumps(result,indent=2))
