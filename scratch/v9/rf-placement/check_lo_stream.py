"""Re-extract LO path vertices, via cuts, and ground ties from the router stream."""
import argparse
import hashlib
import json
from pathlib import Path
import klayout.db as db

p=argparse.ArgumentParser(description=__doc__)
for key in ('gds','tracks','fanout','landings','run','output'):p.add_argument(key,type=Path)
p.add_argument('--tx-control',action='store_true')
a=p.parse_args()
ly=db.Layout();ly.read(str(a.gds))
wc=ly.cell('pt_top_wiring');pdn=ly.cell('pt_pdn')
if ly.dbu!=.001:raise ValueError('unexpected layout unit')
top=ly.cell('pt_chip_top')
for c in (wc,pdn):
    assert sum(i.cell_index==c.cell_index() and str(i.trans)=='r0 0,0' for i in top.each_inst())==1
sub=db.Layout();sub.dbu=ly.dbu
test=sub.create_cell('LO_STREAM_CHECK')
metals={3:42,4:46,5:81};cuts={3:40,4:41}
actual={}
for g in (*metals.values(),*cuts.values()):
    idx=ly.layer(g,0)
    actual[g]=db.Region(wc.begin_shapes_rec(idx)).merged()
    test.shapes(sub.layer(g,0)).insert(actual[g]+db.Region(pdn.begin_shapes_rec(idx)))
tracks=json.loads(a.tracks.read_text())['branches']
lands=json.loads(a.landings.read_text())
placement=json.loads((a.run/'place.json').read_text())
masters=json.loads((a.run/'masters.json').read_text())
hooks={h['net']:h for h in placement['hooks']}
signals={};grounds={}
for branch,b in tracks.items():
    for n,t in b['tracks'].items():
        if n.startswith('VSS'):
            hook=hooks[lands[branch][n][0]['ground_hook']]
            x,y,u,v=hook['piece']
            grounds[branch+'/'+n]=t['path']+[[int(hook['layer'][-1]),(x+u)/2,(y+v)/2]]
            continue
        if a.tx_control and branch!='lo_txbuf':continue
        pts=signals.setdefault(n,[])
        pts.extend(t['path'])
        fs=list(a.fanout.glob(branch+'-'+n+'-*.json'))
        if len(fs)!=2:raise ValueError('missing fanout')
        for f in fs:
            r=json.loads(f.read_text())
            path=[[int(z[-1]),x,y] for z,x,y in r['path']]
            inst,pin=r['terminals'][0]
            block=placement['blocks'][inst];master=masters[block['master']]
            z,x,y=path[0];pt=db.Point(round(x*1000),round(y*1000))
            reached=[]
            for layer,rect in master['pins'][pin]:
                if layer!='Metal'+str(z):continue
                box=db.Trans.from_s(block['trans'])*db.Box(*(round(1000*(v+master['origin'][j%2])) for j,v in enumerate(rect)))
                if box.contains(pt):reached.append(box)
            if not reached:raise ValueError((n,inst,pin))
            cell=ly.cell(block.get('cell',block['master']))
            instance=[i for i in top.each_inst() if i.cell_index==cell.cell_index() and i.trans==db.Trans.from_s(block['trans'])]
            if len(instance)!=1:raise ValueError((inst,'missing physical instance'))
            for box in reached:
                local=box.transformed(instance[0].trans.inverted())
                material=db.Region(db.RecursiveShapeIterator(ly,cell,ly.layer(metals[z],0),local,True)).transformed(instance[0].trans)&db.Region(box)
                if (material&actual[metals[z]]).is_empty():raise ValueError((inst,pin,'no streamed terminal contact'))
                test.shapes(sub.layer(metals[z],0)).insert(material)
            pts.extend(path)
            for i,((z,x,y),(zz,u,v)) in enumerate(zip(path,path[1:])):
                if z==zz:continue
                x,y=round(x*1000),round(y*1000)
                dxs=(-130,) if i==r.get('terminal_array_step') else (-390,130)
                expected=db.Region([db.Box(x+dx,y+dy,x+dx+260,y+dy+260) for dx in dxs for dy in (-390,130)])
                if not (expected-actual[cuts[min(z,zz)]]).is_empty():raise ValueError((n,x,y,'missing via cuts'))
ex=db.LayoutToNetlist(db.RecursiveShapeIterator(sub,test,[]))
ms={z:ex.make_polygon_layer(sub.layer(g,0),'M'+str(z)) for z,g in metals.items()}
for m in ms.values():ex.connect(m)
for z,g in cuts.items():
    v=ex.make_polygon_layer(sub.layer(g,0),'V'+str(z));ex.connect(ms[z],v);ex.connect(v,ms[z+1])
ex.extract_netlist()
def connected(points):
    ids=set()
    for z,x,y in points:
        n=ex.probe_net(ms[z],db.DPoint(x,y))
        if n is None:raise ValueError(('open',z,x,y))
        ids.add(n.cluster_id)
    if len(ids)!=1:raise ValueError(('split',ids))
    return ids.pop()
si={n:connected(pts) for n,pts in signals.items()}
gi={n:connected(pts) for n,pts in grounds.items()}
if len(set(si.values()))!=len(si) or set(si.values())&set(gi.values()):raise ValueError('shorted signal')
a.output.write_text(json.dumps(dict(gds_sha256=hashlib.sha256(a.gds.read_bytes()).hexdigest(),signal_vertices={n:len(pts) for n,pts in signals.items()},grounded=list(gi)),indent=2))
