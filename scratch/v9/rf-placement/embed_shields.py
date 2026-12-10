"""Add screened LO shields to the physical PDN master and its routing abstract."""
import argparse
import json
from pathlib import Path
import klayout.db as db

p=argparse.ArgumentParser(description=__doc__)
for n in ('run','tracks','landings','output'):p.add_argument(n,type=Path)
p.add_argument('--full-layout',action='store_true',help='also write the complete placed chip')
p.add_argument('--fanout',type=Path,help='also mark the complete drawn LO bundle against metal fill')
a=p.parse_args()
a.output.mkdir(exist_ok=True)
ly=db.Layout();ly.read(str(a.run/'placed.gds'))
pdn=ly.cell('pt_pdn')
if ly.dbu!=.001 or pdn is None:raise ValueError('unexpected placed GDS')
instances=[i for i in ly.cell('pt_chip_top').each_inst() if i.cell_index==pdn.cell_index()]
if len(instances)!=1 or str(instances[0].trans)!='r0 0,0':raise ValueError('unexpected PDN placement')
tracks=json.loads(a.tracks.read_text())
half_width=round(tracks.get('shield_width_um',tracks.get('width_um',1.32))*500)
if not tracks['trunks_pass']:raise ValueError('unscreened trunks')
landings=json.loads(a.landings.read_text())
metal={3:42,4:46,5:81};cuts={3:40,4:41}
added={k:db.Region() for k in (*metal.values(),*cuts.values())}
def via(z,x,y):
    for layer in (metal[z],metal[z+1]):added[layer].insert(db.Box(x-450,y-450,x+450,y+450))
    for dx in (-390,130):
        for dy in (-390,130):added[cuts[z]].insert(db.Box(x+dx,y+dy,x+dx+260,y+dy+260))
def nm(t):return round(1000*t)
for branch,b in tracks['branches'].items():
    for name,r in b['tracks'].items():
        if not name.startswith('VSS'):continue
        for (z,x,y),(zz,u,v) in zip(r['path'],r['path'][1:]):
            x,y,u,v=map(nm,(x,y,u,v))
            if z==zz:
                added[metal[z]].insert(db.Box(min(x,u)-half_width,min(y,v)-half_width,max(x,u)+half_width,max(y,v)+half_width))
            else:
                if (x,y)!=(u,v):raise ValueError('offset via')
                via(min(z,zz),x,y)
        tie=landings[branch][name][0]
        via(min(tie['from_layer'],tie['to_layer']),nm(tie['x_um']),nm(tie['y_um']))
names={42:'Metal3',46:'Metal4',81:'Metal5',40:'Via3',41:'Via4'}
abstract=[]
report={}
for g,region in added.items():
    idx=ly.layer(g,0)
    prior=db.Region(pdn.begin_shapes_rec(idx)).merged()
    extra=(region-prior).merged()
    pdn.shapes(idx).insert(extra)
    rects=list(extra.decompose_trapezoids_to_region().each())
    if not rects:continue
    abstract.append('    LAYER '+names[g]+' ;')
    for poly in rects:
        box=poly.bbox()
        if poly.area()!=box.area():raise ValueError('nonrectangular shield')
        abstract.append('      RECT '+' '.join(f'{v/1000:.3f}' for v in (box.left,box.bottom,box.right,box.top))+' ;')
    report[names[g]]=dict(added_area_um2=extra.area()/1e6,rectangles=len(rects))
lef=(a.run/'lef/pt_pdn.lef').read_text()
end='  END\nEND pt_pdn'
if lef.count(end)!=1 or '  OBS\n' not in lef:raise ValueError('unexpected PDN abstract')
(a.output/'pt_pdn.lef').write_text(lef.replace(end,'\n'.join(abstract)+'\n'+end))
if a.fanout:
    from lo_fill_region import lo_fill_region
    keep=lo_fill_region(tracks,a.fanout)
    pdn.shapes(ly.layer(152,5)).insert(keep)
    report['PMNDMY']={'area_um2':keep.area()/1e6}
pdn.write(str(a.output/'pt_pdn.gds'))
if a.full_layout:ly.write(str(a.output/'placed.gds'))
(a.output/'added.json').write_text(json.dumps(report,indent=2))
