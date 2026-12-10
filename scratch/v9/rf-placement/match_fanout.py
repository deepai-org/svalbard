"""Tune LO fanout lengths on the same metal by inserting checked Manhattan jogs."""
import argparse
import json
import shutil
from pathlib import Path
import klayout.db as db

p=argparse.ArgumentParser(description=__doc__)
for name in ('run','fanout','lengths','output'):p.add_argument(name,type=Path)
p.add_argument('branch')
p.add_argument('--layer',choices=['Metal3','Metal4','Metal5'],help='equalize length on one layer')
p.add_argument('--fine',action='store_true',help='also tune short segments with a 3.5 um jog span')
a=p.parse_args()
span,margin,stride=(3500,2600,1500) if a.fine else (6000,4000,5000)
a.output.mkdir(exist_ok=True)
routes={}
for f in a.fanout.glob('*.json'):
    r=json.loads(f.read_text())
    if 'path' in r:routes[f.name]=r
    shutil.copyfile(f,a.output/f.name)
rows=json.loads(a.lengths.read_text())[a.branch]['routes']
if any('length_um' not in r for r in rows.values()):raise ValueError('branch is incomplete')
def measured(row):return row['layer_um'][a.layer] if a.layer else row['length_um']
target=max(map(measured,rows.values()))
ly=db.Layout();ly.read(str(a.run/'placed.gds'))
if ly.dbu!=.001:raise ValueError('expected nanometer units')
top=ly.cell('pt_chip_top')
def nm(v):return round(v*1000)
def box(p,q,h):
    x,y=p;u,v=q
    return db.Box(min(x,u)-h,min(y,v)-h,max(x,u)+h,max(y,v)+h)
blocks=json.loads((a.run/'floorplan.json').read_text())['blocks']
pads=json.loads((a.run/'pads.json').read_text())['pads']
protected=[b['rect'] for n,b in blocks.items() if n in ('qvco','lna') or n.startswith(('lna_ind','lna_deg'))]
protected += [r for n,v in pads.items() if n.startswith('pad_rf_') for r in v['footprint']]
keepout=db.Region([db.Box(*map(nm,r)) for r in protected]).sized(200000)
def drawn(layer,skip_file,skip_step,window):
    obs=db.Region()
    for name,r in routes.items():
        for i,(p,q) in enumerate(zip(r['path'],r['path'][1:])):
            if layer not in (p[0],q[0]) or (name==skip_file and i==skip_step):continue
            h=450 if p[0]!=q[0] else (220 if layer=='Metal5' else 140) if i in r.get('taper_steps',[]) else nm(r['width_um'][int(layer[-1])-3]/2)
            b=box(tuple(map(nm,p[1:])),tuple(map(nm,q[1:])),h)
            if b.touches(window):obs.insert(b)
    return obs
summary={}
for net,row in rows.items():
    remaining=nm(target-measured(row))
    for name,r in routes.items():
        if not name.startswith(a.branch+'-'+net+'-') or 'terminals' not in r:continue
        original=list(r['path'])
        for i in reversed(range(len(original)-1)):
            if remaining<10:break
            p,q=original[i:i+2];layer=p[0]
            if a.layer and layer!=a.layer:continue
            if layer!=q[0] or i in r.get('taper_steps',[]):continue
            x,y=map(nm,p[1:]);u,v=map(nm,q[1:]);dx=(u>x)-(u<x);dy=(v>y)-(v<y)
            length=abs(u-x)+abs(v-y)
            if length<2*margin+span:continue
            window=box((x,y),(u,v),min(160000,remaining//2)+3000)
            obs=drawn(layer,name,i,window)+(keepout & db.Region(window))
            for g in {'Metal3':[42,38,40,37],'Metal4':[46,40,41,37,75],'Metal5':[81,41,37,75]}[layer]:
                idx=ly.find_layer(g,0)
                if idx is None:continue
                shapes=db.Region(db.RecursiveShapeIterator(ly,top,idx,window,True))
                obs+=shapes.sized(2300) if g==75 else shapes
            obs=obs.merged()
            half=round(r['width_um'][int(layer[-1])-3]*500)
            best=None
            for distance in range(margin,length-margin-span+1,stride):
                start=(x+dx*distance,y+dy*distance);end=(start[0]+dx*span,start[1]+dy*span)
                for sign in (-1,1):
                    lo,hi=0,min(160000,remaining//2)//5
                    while lo<hi:
                        mid=(lo+hi+1)//2;off=sign*mid*5
                        m=(start[0]-dy*off,start[1]+dx*off);n=(end[0]-dy*off,end[1]+dx*off)
                        wire=db.Region([box(start,m,half),box(m,n,half),box(n,end,half)])
                        if (wire.sized(1200)&obs).is_empty():lo=mid
                        else:hi=mid-1
                    if lo*5>=3000 and (best is None or lo*5>best[0]):best=(lo*5,start,end,sign)
                if best and best[0]*2>=remaining-9:break
            if not best:continue
            depth,start,end,sign=best
            offset=(-dy*sign*depth,dx*sign*depth)
            mids=[start,(start[0]+offset[0],start[1]+offset[1]),(end[0]+offset[0],end[1]+offset[1]),end]
            r['path'][i+1:i+1]=[[layer,xx/1000,yy/1000] for xx,yy in mids]
            r['taper_steps']=[j+4 if j>i else j for j in r.get('taper_steps',[])]
            if r.get('terminal_array_step',-1)>i:r['terminal_array_step']+=4
            r['modeled_ohm']+=2*depth/1000*(.06 if layer=='Metal5' else .09)/r['width_um'][int(layer[-1])-3]
            remaining-=2*depth
            (a.output/name).write_text(json.dumps(r,indent=2))
    summary[net]=dict(target_um=target,remaining_um=remaining/1000)
(a.output/'tuning.json').write_text(json.dumps(summary,indent=2))
