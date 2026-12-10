"""Stream narrow M5 LO terminal escapes and test their through-via connectivity."""
import argparse
import json
from pathlib import Path

import klayout.db as db

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('directory', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
args.output.mkdir(exist_ok=True)
routes = [json.loads(p.read_text()) for p in sorted(args.directory.glob('lo_txbuf-*-lo_txbuf_*.json'))]
routes = [r for r in routes if 'terminal_array' in r and 'path' in r]
if not routes:
    raise ValueError('no completed terminal array routes')
layers = {'Metal4': 46, 'Metal5': 81}
for positive in (True, False):
    layout = db.Layout()
    layout.dbu = .001
    cell = layout.create_cell('LO_TERMINAL_ACCESS')
    probes = []
    for route in routes:
        index = route['terminal_array_step']
        path = route['path']
        a, x, y = path[index]
        if path[index+1] != ['Metal4', x, y] or a != 'Metal5':
            raise ValueError('expected M5 to M4 access')
        x, y = round(x*1000), round(y*1000)
        for metal in layers.values():
            cell.shapes(layout.layer(metal, 0)).insert(db.Box(x-220,y-450,x+220,y+450))
        if positive:
            for dy in (-390,130):
                cell.shapes(layout.layer(41,0)).insert(db.Box(x-130,y+dy,x+130,y+dy+260))
        last = max([index+1]+[i+1 for i in route['taper_steps']])
        for j in route['taper_steps']:
            layer, x, y = path[j]
            other, u, v = path[j+1]
            if layer != other:raise ValueError('expected a planar taper')
            x,y,u,v = [round(1000*t) for t in (x,y,u,v)]
            half = 220 if layer=='Metal5' else 140
            cell.shapes(layout.layer(layers[layer],0)).insert(db.Box(min(x,u)-half,min(y,v)-half,max(x,u)+half,max(y,v)+half))
        probes.append((route['net'],path[0],path[last]))
    file = args.output/('joined.gds' if positive else 'cuts-removed.gds')
    layout.write(str(file))
    read = db.Layout()
    read.read(str(file))
    ex = db.LayoutToNetlist(db.RecursiveShapeIterator(read,read.top_cell(),[]))
    wires = {n:ex.make_polygon_layer(read.layer(m,0),n) for n,m in layers.items()}
    cuts = ex.make_polygon_layer(read.layer(41,0),'Via4')
    for region in wires.values():
        ex.connect(region)
        ex.connect(region,cuts)
    ex.extract_netlist()
    seen = set()
    for name,start,end in probes:
        ids = [ex.probe_net(wires[m],db.DPoint(x,y)).cluster_id for m,x,y in (start,end)]
        if (ids[0]==ids[1])!=positive or seen.intersection(ids):raise ValueError((name,ids))
        seen.update(ids)
    print(file.name, [name for name,_,_ in probes], flush=True)
