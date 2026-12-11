"""Intersect selected nets with every other DEF net's modeled streamed routing metal."""
import argparse
import collections
import glob
import json
from pathlib import Path
import sys
import klayout.db as db

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('source',type=Path)
parser.add_argument('output',type=Path)
parser.add_argument('nets',nargs='+')
args=parser.parse_args()
sys.path.insert(0,'/src/projects/programmable_transceiver_platform/integration/assembly')
from route_rc_gate import parse_def

ly=db.Layout()
options=db.LoadLayoutOptions()
cfg=options.lefdef_config
cfg.map_file='/pdk/gf180mcuD/libs.tech/klayout/tech/gf180mcu.map'
cfg.read_lef_with_def=False
cfg.lef_files=['/pdk/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/techlef/gf180mcu_fd_sc_mcu7t5v0__nom.tlef',
               '/asm/hookmc_vias.lef']+sorted(glob.glob('/run/lef/*.lef'))
cfg.produce_net_names=True
cfg.net_property_name='net'
cfg.produce_cell_outlines=False
cfg.produce_regions=False
cfg.produce_blockages=False
cfg.produce_obstructions=False
cfg.produce_labels=False
ly.read(str(args.source),options)
top=ly.top_cell()
regions=collections.defaultdict(lambda: collections.defaultdict(db.Region))
layers=(34,36,42,46,81)
for layer in layers:
    for shape in top.shapes(ly.layer(layer,0)).each():
        net=shape.property('net')
        if net is None: raise ValueError(f'unlabeled top routing shape on {layer}')
        regions[net][layer].insert(shape.polygon)
names=set(regions)
# Account also for zero-length and via-only routes.
import re
nets_text=args.source.read_text().split('\nNETS ',1)[1].split('\nEND NETS',1)[0]
names.update(re.findall(r'(?m)^\s*- (\S+)',nets_text))
_,routes=parse_def(args.source,names)
via_shapes={}
via_count=0
for net,route in routes.items():
    for _,(x,y),_,via in route['vias']:
        if via not in via_shapes:
            cell=ly.cell('VIA_'+via)
            if cell is None:raise ValueError('missing physical via '+via)
            via_shapes[via]={layer:db.Region(cell.begin_shapes_rec(ly.layer(layer,0))) for layer in layers}
        for layer,r in via_shapes[via].items():
            if not r.is_empty():regions[net][layer].insert(r.moved(x,y))
        via_count+=1


chip=db.Layout();chip.read('/run/placed.gds')
instance=next(i for i in chip.cell('pt_chip_top').each_inst() if i.cell.name=='pt_direct_land')
result={}
for layer in layers:
 li=chip.find_layer(layer,0)
 if li is None:continue
 land=db.Region(instance.cell.begin_shapes_rec(li)).transformed(instance.trans).merged()
 for net in args.nets:
    hits=(regions[net][layer].sized(1) & land).merged()
    if not hits.is_empty():result.setdefault(net,{})[layer]=[str(v.bbox().to_dtype(ly.dbu)) for v in hits.each()]
args.output.write_text(json.dumps(result,indent=2))
