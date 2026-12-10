"""Extract the amended PDN master and cut each LO shield tie as a negative control."""
import argparse
import hashlib
import json
from pathlib import Path
import klayout.db as db

p=argparse.ArgumentParser(description=__doc__)
for name in ('run','tracks','landings','pdn','output'):p.add_argument(name,type=Path)
a=p.parse_args()
tracks=json.loads(a.tracks.read_text())['branches']
landings=json.loads(a.landings.read_text())
hooks={r['net']:r for r in json.loads((a.run/'place.json').read_text())['hooks']}
metal={3:42,4:46,5:81};cuts={3:40,4:41}
def extract(cut):
    ly=db.Layout();ly.read(str(a.pdn));cell=ly.cell('pt_pdn')
    if cut:
        remove={z:db.Region() for z in cuts}
        for branch,shields in landings.items():
            for sites in shields.values():
                r=sites[0];z=min(r['from_layer'],r['to_layer'])
                x,y=[round(r[i]*1000) for i in ('x_um','y_um')]
                remove[z].insert(db.Box(x-400,y-400,x+400,y+400))
        for z,region in remove.items():
            idx=ly.layer(cuts[z],0)
            existing=db.Region(cell.shapes(idx))
            diff=(existing&region).area()
            count=sum(min(site[0]['from_layer'],site[0]['to_layer'])==z for b in landings.values() for site in b.values())
            if diff!=count*4*260**2:raise ValueError('unexpected cuts at tie locations')
            result=existing-region
            cell.shapes(idx).clear();cell.shapes(idx).insert(result)
    ex=db.LayoutToNetlist(db.RecursiveShapeIterator(ly,cell,[]))
    ms={z:ex.make_polygon_layer(ly.layer(g,0),'M'+str(z)) for z,g in metal.items()}
    for z,m in ms.items():ex.connect(m)
    for z,g in cuts.items():
        v=ex.make_polygon_layer(ly.layer(g,0),'V'+str(z));ex.connect(ms[z],v);ex.connect(v,ms[z+1])
    ex.extract_netlist()
    def probe(z,x,y):
        n=ex.probe_net(ms[z],db.DPoint(x,y))
        if n is None:raise ValueError('unconnected probe')
        return n.cluster_id
    def hook(r):
        x,y,u,v=r['piece'];return probe(int(r['layer'][-1]),(x+u)/2,(y+v)/2)
    power={hook(r) for name,r in hooks.items() if name.startswith('VDD__') and r['layer'] in ('Metal3','Metal4','Metal5')}
    result={}
    for b,items in landings.items():
        for name,sites in items.items():
            ids={probe(*pt) for pt in tracks[b]['tracks'][name]['path']}
            if len(ids)!=1 or ids&power:raise ValueError((b,name,'open or short to VDD'))
            connected=hook(hooks[sites[0]['ground_hook']]) in ids
            if connected==cut:raise ValueError((b,name,'ground mismatch',cut))
            result[b+'/'+name]=connected
    return result
a.output.write_text(json.dumps(dict(sha256=hashlib.sha256(a.pdn.read_bytes()).hexdigest(),grounded=extract(False),ties_cut=extract(True)),indent=2))
