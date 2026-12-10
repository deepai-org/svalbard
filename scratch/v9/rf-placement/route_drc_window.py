"""Materialize identical physical windows covering both old and new critical routes for differential DRC."""
import argparse
from pathlib import Path
import json
import sys
import klayout.db as db

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform/integration/assembly'))
from route_rc_gate import parse_def
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('base',type=Path)
p.add_argument('candidate',type=Path)
p.add_argument('out',type=Path)
p.add_argument('names',nargs='+')
args=p.parse_args()
bb=db.Box()
for root in (args.base,args.candidate):
    _,nets=parse_def(root/'route/routed.def',set(args.names))
    for n in args.names:
        for layer,a,b,width in nets[n]['segs']:
            bb+=db.Box(db.Point(*a),db.Point(*b)).enlarged(round(width*500))
        for _,pt,_,_ in nets[n]['vias']:
            bb+=db.Box(db.Point(*pt),db.Point(*pt)).enlarged(2000)
outer=bb.enlarged(25000)
for name,root in [('control',args.base),('candidate',args.candidate)]:
    src=db.Layout();src.read(str(root/'chip/pt_chip_top.gds'))
    top=src.cell('pt_chip_top')
    if src.dbu!=.001:raise ValueError('expected nanometer database units')
    out=db.Layout();out.dbu=src.dbu;dest=out.create_cell('physical_window')
    for idx in src.layer_indexes():
        it=db.RecursiveShapeIterator(src,top,idx,outer,True)
        r=db.Region(it)&db.Region(outer)
        if not r.is_empty():dest.shapes(out.layer(src.get_info(idx))).insert(r)
    out.write(str(args.out/(name+'.gds')))
print(json.dumps(dict(window_um=str(outer.to_dtype(.001)),modified_geometry_envelope_um=str(bb.to_dtype(.001)))))
