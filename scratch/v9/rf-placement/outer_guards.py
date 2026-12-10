"""Find legal parallel ground guard segments beside the outer LO signal lanes."""
import argparse
import copy
import json
from pathlib import Path
import klayout.db as db

p=argparse.ArgumentParser(description=__doc__)
for arg in ('run','stream','tracks','output'):p.add_argument(arg,type=Path)
p.add_argument('--min-length',type=float,default=80.)
a=p.parse_args()
data=json.loads(a.tracks.read_text())
width=data.get('width_um',1.32);shield=data.get('shield_width_um',width)
distance=(width+shield)/2+1.2
ly=db.Layout();ly.read(str(a.stream))
if ly.dbu!=.001:raise ValueError('unexpected database units')
top=ly.cell('pt_chip_top')
blocks=json.loads((a.run/'floorplan.json').read_text())['blocks']
pads=json.loads((a.run/'pads.json').read_text())['pads']
rects=[v['rect'] for n,v in blocks.items() if n in ('qvco','lna') or n.startswith(('lna_ind','lna_deg'))]
rects.extend(r for n,v in pads.items() if n.startswith('pad_rf_') for r in v['footprint'])
keep=db.Region([db.Box(*(round(1000*v) for v in r)) for r in rects]).sized(200000)
guard={z:db.Region() for z in (3,4,5)}
for branch,b in data['branches'].items():
    tracks=b['tracks']
    for signal,neighbor in [('LO_IP','VSS_1'),('LO_QN','VSS_3')]:
        path=tracks[signal]['path'];other=tracks[neighbor]['path']
        if len(path)!=len(other):raise ValueError('lane vertices do not correspond')
        for i,(start,end) in enumerate(zip(path,path[1:])):
            z,x,y=start;zz,u,v=end
            if z!=zz or abs(x-u)+abs(y-v)<a.min_length+10:continue
            adj=other[i]
            if y==v:
                side=1 if y>adj[2] else -1
                lo,hi=sorted([x,u]);line=[[z,lo+5,y+side*distance],[z,hi-5,y+side*distance]]
            else:
                side=1 if x>adj[1] else -1
                lo,hi=sorted([y,v]);line=[[z,x+side*distance,lo+5],[z,x+side*distance,hi-5]]
            (z,x,y),(_,u,v)=line
            h=round(500*shield)
            rect=db.Box(round(1000*x)-h,round(1000*y)-h,round(1000*u)+h,round(1000*v)+h)
            wire=db.Region(rect);window=rect.enlarged(1200)
            if not (wire&keep).is_empty():continue
            obs=guard[z]
            for g in {3:(42,38,40,37),4:(46,40,41,75,37),5:(81,41,75,37)}[z]:
                idx=ly.find_layer(g,0)
                if idx is None:continue
                near=db.Region(db.RecursiveShapeIterator(ly,top,idx,window,True))&db.Region(window)
                obs=obs+near
            if not (wire.sized(1200)&obs).is_empty():continue
            guard[z].insert(rect)
            key=f'VSS_outer_{signal}_{i}'
            tracks[key]=dict(path=[[j,round(xx,4),round(yy,4)] for j,xx,yy in line],length_um={str(z):round(hi-lo-10,4)},via_arrays=[])
a.output.write_text(json.dumps(data))
