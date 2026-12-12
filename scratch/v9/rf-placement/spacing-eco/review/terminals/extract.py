import hashlib, os
from pathlib import Path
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
print('Extracting full netlist', flush=True)
ex.extract_netlist()
print('Full netlist extracted', flush=True)
def cluster(layer,point):
    net=ex.probe_net(layers[layer],db.DPoint(*point))
    return (net.circuit().name,net.cluster_id) if net is not None else None

inputs={}
for filename in [args.gds,'/run/probe-pins.json',__file__]:
    with open(filename,'rb') as stream: inputs[filename]=hashlib.file_digest(stream,'sha256').hexdigest()
checkpoint=Path(args.output+'.checkpoint')
targets=json.load(open('/run/probe-pins.json'))
report={}
if checkpoint.exists():
    saved=json.loads(checkpoint.read_text()); assert saved['inputs']==inputs
    report=saved['report']
def measure(ports):
    by_port={}
    for pin,rects in ports.items():
        hits=set()
        for layer,x1,y1,x2,y2 in rects:
            hit=cluster(layer,((x1+x2)/2,(y1+y2)/2))
            if hit: hits.add(hit)
        by_port[pin]=hits
    common=set.intersection(*by_port.values())
    return dict(connected=len(common)==1,common=sorted(common),pins={k:sorted(v) for k,v in by_port.items()})
# Reprobe every distinct stored physical cluster before reusing its numeric identity.
witnesses={}
for name,value in report.items():
    for pin,hits in value['pins'].items():
        key=tuple(tuple(x) for x in hits)
        if key not in witnesses: witnesses[key]=(name,pin)
for key,(name,pin) in witnesses.items():
    hits=set()
    for layer,x1,y1,x2,y2 in targets[name][pin]:
        hit=cluster(layer,((x1+x2)/2,(y1+y2)/2))
        if hit:hits.add(hit)
    assert tuple(sorted(hits))==key
for name,ports in targets.items():
    if name in report:continue
    report[name]=measure(ports)
    if len(report)%25==0:
        tmp=checkpoint.with_suffix('.tmp')
        tmp.write_text(json.dumps(dict(inputs=inputs,report=report)))
        os.replace(tmp,checkpoint)
        print(len(report),'nets probed',flush=True)
assert set(report)==set(targets)
tmp=Path(args.output+'.tmp')
tmp.write_text(json.dumps(report,indent=2))
os.replace(tmp,args.output)
