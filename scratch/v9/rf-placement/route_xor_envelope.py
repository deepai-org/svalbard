"""Bound every physical change in the streamed routing cell and test DRC window coverage."""
import argparse
import json
from pathlib import Path
import klayout.db as db

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('base',type=Path);p.add_argument('candidate',type=Path);p.add_argument('window',type=Path)
a=p.parse_args()
layouts=[]
for path in (a.base,a.candidate):
    ly=db.Layout();ly.read(str(path))
    if ly.dbu!=.001:raise ValueError('expected nanometer database units')
    layouts.append(ly)
window=db.DBox.from_s(json.loads(a.window.read_text())['window_um']).to_itype(.001)
def region(ly,info):
    li=ly.find_layer(*info)
    return db.Region() if li is None else db.Region(ly.cell('pt_top_wiring').begin_shapes_rec(li))
keys={(i.layer,i.datatype) for ly in layouts for i in ly.layer_infos()}
result={}
for key in sorted(keys):
    delta=region(layouts[0],key)^region(layouts[1],key)
    if not delta.is_empty():
        result[str(key)]=dict(polygons=delta.count(),area_um2=delta.area()*1e-6,
                              outside_window_um2=(delta-db.Region(window)).area()*1e-6)
print(json.dumps(result,indent=2))
raise SystemExit(not result or any(r['outside_window_um2'] for r in result.values()))
