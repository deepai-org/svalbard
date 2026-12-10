"""Probe a drawn signal and every regular routed net for physical joins on the streamed GDS."""
import argparse
import json
import re
import sys
from pathlib import Path
import klayout.db as db

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform/integration/assembly'))
from route_rc_gate import parse_def

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('gds',type=Path)
p.add_argument('routed_def',type=Path)
p.add_argument('target')
p.add_argument('run',type=Path)
p.add_argument('--open-inductors',action='store_true',help='open the winding at the four RF inductors, retaining their physical terminal metal')
p.add_argument('--also',nargs='*',default=[])
args=p.parse_args()
layout=db.Layout()
layout.read(str(args.gds))
top=layout.cell('pt_chip_top')
read=lambda name:json.loads((args.run/(name+'.json')).read_text())
instances=read('place')['blocks']|read('pads')['pads']
masters=read('masters')
opened=[]
if args.open_inductors:
    for name in ('lna_ind_n','lna_ind_p','lna_deg_n','lna_deg_p'):
        inst=instances[name]
        master=masters[inst['master']]
        transform=db.Trans.from_s(inst['trans'])
        matches=[i for i in top.each_inst() if i.cell.name==master['cell'] and i.trans==transform]
        if len(matches)!=1:raise ValueError(f'{name}: expected one winding instance')
        old=matches[0].cell
        new=layout.create_cell('probe_winding_ports_'+name)
        pads={}
        for pin in ('A','B'):
            pads[pin]=db.Region()
            for layer,rect in master['pins'][pin]:
                if layer!='Metal5':raise ValueError('unexpected winding pin layer')
                box=db.Box(*(round((v+master['origin'][i%2])/layout.dbu) for i,v in enumerate(rect)))
                pads[pin].insert(box)
            idx=layout.layer(81,0)
            physical=db.Region(old.begin_shapes_rec(idx))
            if not (pads[pin]-physical).is_empty():raise ValueError(f'{name}/{pin}: abstract exceeds physical terminal')
            new.shapes(idx).insert(pads[pin].merged())
        if not (pads['A']&pads['B']).is_empty():raise ValueError('winding terminal abstracts overlap')
        matches[0].cell_index=new.cell_index()
        opened.append(name)
ex=db.LayoutToNetlist(db.RecursiveShapeIterator(layout,top,[]))
layers={}
for layer,number in zip(('Metal1','Via1','Metal2','Via2','Metal3','Via3','Metal4','Via4','Metal5'),(34,35,36,38,42,40,46,41,81)):
    region=ex.make_polygon_layer(layout.layer(number,0),layer)
    layers[layer]=region
    ex.connect(region)
for i in range(1,4):
    ex.connect(layers[f'Metal{i}'],layers[f'Via{i}'])
    ex.connect(layers[f'Via{i}'],layers[f'Metal{i+1}'])
plate=ex.make_polygon_layer(layout.layer(75,0),'FuseTop')
cap_vias=layers['Via4'] & plate
metal_vias=layers['Via4'] - plate
ex.register(cap_vias,'V4_cap');ex.register(metal_vias,'V4_metal')
for region in (plate,cap_vias,metal_vias):ex.connect(region)
ex.connect(layers['Metal4'],metal_vias);ex.connect(metal_vias,layers['Metal5'])
ex.connect(layers['Metal5'],cap_vias);ex.connect(cap_vias,plate)
ex.extract_netlist()
def cluster(layer,point):
    net=ex.probe_net(layers[layer],db.DPoint(*point))
    return (net.circuit().name,net.cluster_id) if net is not None else None
names=set(re.findall(r'(?m)^\s*- (\S+)',args.routed_def.read_text()))
_,routes=parse_def(args.routed_def,names)
probes={}
for name,route in routes.items():
    if not route['segs']:continue
    ln,a,b,w=max(route['segs'],key=lambda s:abs(s[2][0]-s[1][0])+abs(s[2][1]-s[1][1]))
    probes[name]=cluster(ln,[(a[i]+b[i])/2000 for i in (0,1)])
results={}
for target in [args.target,*args.also]:
    key=probes[target]
    pins={}
    for name,pin in routes[target]['conn']:
        if name.startswith('antd_'):continue
        inst=instances[name]
        master=masters[inst['master']]
        hits=[]
        for layer,rect in master['pins'][pin]:
            if layer not in layers:continue
            center=db.Point(*(round(((rect[i]+rect[i+2])/2+master['origin'][i])/layout.dbu) for i in (0,1)))
            point=(db.Trans.from_s(inst['trans'])*center).to_dtype(layout.dbu)
            hits.append(cluster(layer,(point.x,point.y)))
        pins[name+'/'+pin]=hits
    merged=sorted(n for n,k in probes.items() if k==key and n!=target)
    missing=sorted(n for n,k in probes.items() if k is None)
    results[target]=dict(physical_cluster=key,other_nets_in_cluster=merged,pins=pins,
                         connected=key is not None and not merged and all(key in hits for hits in pins.values()))
print(json.dumps(dict(open_windings=opened,routed_nets_probed=len(probes),unprobed=missing,signals=results),indent=2))
sys.exit(bool(missing) or not all(v['connected'] for v in results.values()))
