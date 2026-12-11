import argparse
import json
import klayout.db as db
parser = argparse.ArgumentParser(description="Extract RF port connectivity from a streamed layout.")
parser.add_argument('--gds', default='/run/preroute/pt_chip_top.gds')
parser.add_argument('--output', default='/run/pre-pin-probes.json')
args = parser.parse_args()
layout=db.Layout()
layout.read(args.gds)
top=layout.cell('pt_chip_top')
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

report={}
for name,ports in json.load(open('/run/probe-pins.json')).items():
    by_port={}
    for pin,rects in ports.items():
        hits=set()
        for layer,x1,y1,x2,y2 in rects:
            hit=cluster(layer,((x1+x2)/2,(y1+y2)/2))
            if hit: hits.add(hit)
        by_port[pin]=hits
    common=set.intersection(*by_port.values())
    report[name]=dict(connected=len(common)==1,common=sorted(common),pins={k:sorted(v) for k,v in by_port.items()})
with open(args.output,'w') as f:json.dump(report,f,indent=2)
