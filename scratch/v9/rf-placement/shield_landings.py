"""Find 2x2 shield-via landings directly on exposed, named ground-hook metal."""
import argparse
import json
from pathlib import Path
import klayout.db as db

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('run',type=Path)
p.add_argument('tracks',type=Path)
p.add_argument('output',type=Path)
a=p.parse_args()
layout=db.Layout()
layout.read(str(a.run/'placed.gds'))
top=layout.cell('pt_chip_top')
place=json.loads((a.run/'place.json').read_text())
hooks=[]
for h in place['hooks']:
    if h['net'].partition('__')[0]=='VSS':
        hooks.append((int(h['layer'][-1]),db.Box(*[round(v/layout.dbu) for v in h['piece']]),h['net']))
# Follow each uninterrupted physical PDN polygon to a named ground hook.
pdn=layout.cell('pt_pdn')
ground=[]
for z,layer in ((4,46),(5,81)):
    metal=db.Region(pdn.begin_shapes_rec(layout.layer(layer,0))).merged()
    polarity={}
    for h in place['hooks']:
        if h['layer']!=f'Metal{z}':continue
        rect=db.Box(*[round(v/layout.dbu) for v in h['piece']])
        polarity.setdefault(h['net'].partition('__')[0],db.Region()).insert(rect)
    vss=metal.interacting(polarity.get('VSS',db.Region()))
    for poly in vss.each():
        reg=db.Region(poly)
        if not (reg & polarity.get('VDD',db.Region())).is_empty():raise ValueError('mixed-polarity PDN polygon')
        hook=next((n for zz,r,n in hooks if zz==z and not (reg&db.Region(r)).is_empty()),None)
        if hook:
            inner=reg.sized(-450)
            ground.append((z,reg,inner,hook))
tracks=json.loads(a.tracks.read_text())['branches']
results={}
for sink,branch in tracks.items():
    per_shield={}
    for name,track in branch.get('tracks',{}).items():
        if not name.startswith('VSS'):continue
        found=[]
        for (z,x,y),(zz,u,v) in zip(track['path'],track['path'][1:]):
            if z!=zz:continue
            x,y,u,v=(round(t/layout.dbu) for t in (x,y,u,v))
            centerline=db.Region(db.Box(min(x,u)-210,min(y,v)-210,max(x,u)+210,max(y,v)+210))
            for metal,region,inner,hook in ground:
                if abs(metal-z)!=1 or not centerline.bbox().overlaps(inner.bbox()):continue
                window=(centerline & inner)
                if window.is_empty():continue
                for piece in window.decompose_trapezoids_to_region().each():
                    point=piece.bbox().center()
                    cx=round(point.x/5)*5;cy=round(point.y/5)*5
                    landing=db.Region(db.Box(cx-450,cy-450,cx+450,cy+450))
                    if not (landing-region).is_empty() or not centerline.bbox().contains(db.Point(cx,cy)):continue
                    cut_layer={3:40,4:41}[min(z,metal)]
                    # Reject pre-existing cuts or MIM plates around the proposed 0.78 µm via array.
                    keep=db.Box(cx-1050,cy-1050,cx+1050,cy+1050)
                    blocked=False
                    for layer in ([cut_layer,75] if cut_layer==41 else [cut_layer]):
                        li=layout.find_layer(layer,0)
                        if li is not None and not (db.Region(top.begin_shapes_rec_overlapping(li,keep)) & db.Region(keep)).is_empty():
                            blocked=True;break
                    if not blocked:
                        found.append(dict(x_um=cx*layout.dbu,y_um=cy*layout.dbu,from_layer=z,to_layer=metal,ground_hook=hook))
        per_shield[name]=found
    results[sink]=per_shield
a.output.write_text(json.dumps(results,indent=2))
