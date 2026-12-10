"""Stream LO trunks with real VSS strap polygons, and re-extract their shield ties."""
import argparse
import hashlib
import json
from pathlib import Path
import klayout.db as db

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('run',type=Path)
p.add_argument('tracks',type=Path)
p.add_argument('landings',type=Path)
p.add_argument('output',type=Path)
a=p.parse_args()
a.output.mkdir(exist_ok=True)
tracks=json.loads(a.tracks.read_text())
if tracks['combined_spacing_conflicts']:raise ValueError('conflicting branches')
landings=json.loads(a.landings.read_text())
hooks={h['net']:h for h in json.loads((a.run/'place.json').read_text())['hooks']}
base=db.Layout();base.read(str(a.run/'placed.gds'))
if base.dbu!=.001:raise ValueError('unexpected database units')
pdn=base.cell('pt_pdn')
metal={3:42,4:46,5:81}
cut={3:40,4:41}
pdn_regions={z:db.Region(pdn.begin_shapes_rec(base.layer(m,0))).merged() for z,m in metal.items() if z>=4}
def point(v):return round(v*1000)
def via(cell,ly,z,x,y,add_cuts=True):
    for layer in [metal[z],metal[z+1]]:
        cell.shapes(ly.layer(layer,0)).insert(db.Box(x-450,y-450,x+450,y+450))
    if not add_cuts:return
    for dx in (-390,130):
        for dy in (-390,130):
            cell.shapes(ly.layer(cut[z],0)).insert(db.Box(x+dx,y+dy,x+dx+260,y+dy+260))
def stream(draw_ties):
    ly=db.Layout();ly.dbu=.001
    cell=ly.create_cell('LO_SHIELD_CONTROL')
    probes={}
    for branch,info in tracks['branches'].items():
        if info.get('no_corridor'):continue
        if info['conflicts'] or info['placed_conflicts'] or not info['physical_obstacles_checked']:raise ValueError(branch)
        for net,t in info['tracks'].items():
            pts=t['path']
            record={'vertices':pts}
            probes[(branch,net)]=record
            for (z,x,y),(zz,u,v) in zip(pts,pts[1:]):
                x,y,u,v=map(point,(x,y,u,v))
                if z!=zz:
                    if (x,y)!=(u,v):raise ValueError('offset via')
                    via(cell,ly,min(z,zz),x,y)
                else:
                    cell.shapes(ly.layer(metal[z],0)).insert(db.Box(min(x,u)-660,min(y,v)-660,max(x,u)+660,max(y,v)+660))
            if net.startswith('VSS'):
                site=landings[branch][net][0]
                z=site['to_layer'];x=point(site['x_um']);y=point(site['y_um'])
                pad=db.Region(db.Box(x-450,y-450,x+450,y+450))
                strap=pdn_regions[z].interacting(pad)
                hook=hooks[site['ground_hook']]
                b=db.Box(*map(point,hook['piece']))
                if strap.count()!=1 or not (pad-strap).is_empty() or (db.Region(b)&strap).is_empty():raise ValueError('ground landing lost its named hook')
                cell.shapes(ly.layer(metal[z],0)).insert(strap)
                record['ground']=[z,b.center().x/1000,b.center().y/1000]
                via(cell,ly,min(z,site['from_layer']),x,y,add_cuts=draw_ties)
    path=a.output/('grounded.gds' if draw_ties else 'tie-cuts-removed.gds')
    ly.write(str(path))
    read=db.Layout();read.read(str(path))
    ex=db.LayoutToNetlist(db.RecursiveShapeIterator(read,read.top_cell(),[]))
    ms={z:ex.make_polygon_layer(read.layer(m,0),'M'+str(z)) for z,m in metal.items()}
    for region in ms.values():ex.connect(region)
    for z,c in cut.items():
        r=ex.make_polygon_layer(read.layer(c,0),'V'+str(z))
        ex.connect(r);ex.connect(ms[z],r);ex.connect(r,ms[z+1])
    ex.extract_netlist()
    def key(pt):
        z,x,y=pt;n=ex.probe_net(ms[z],db.DPoint(x,y))
        return n.cluster_id if n is not None else None
    rows={};grounds=set();signals={}
    for (branch,net),r in probes.items():
        ids={key(pt) for pt in r['vertices']}
        if None in ids or len(ids)!=1:raise ValueError(f'open on {branch}/{net}')
        ident=ids.pop()
        row={'vertices_connected':True}
        if 'ground' in r:
            ground=key(r['ground'])
            if ground is None:raise ValueError('unprobed ground hook')
            grounds.add(ground);row['reaches_ground_hook']=ident==ground
        else:signals.setdefault(net,set()).add(ident)
        rows[branch+'/'+net]=row
    for net,ids in signals.items():
        if ids & grounds or any(ids & other for name,other in signals.items() if name!=net):raise ValueError('signal short')
    return dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),branches=rows)
positive=stream(True);negative=stream(False)
for result,expected in [(positive,True),(negative,False)]:
    flags=[r['reaches_ground_hook'] for r in result['branches'].values() if 'reaches_ground_hook' in r]
    if not flags or any(v!=expected for v in flags):raise ValueError('shield control mismatch')
(a.output/'result.json').write_text(json.dumps(dict(grounded=positive,cut=negative),indent=2))
