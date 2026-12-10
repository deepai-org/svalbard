"""Compare all streamed top-level wiring metal and vias, including hierarchical via cells."""
import json
import sys
from klayout import db

def read(path):
    ly=db.Layout()
    ly.read(path)
    cell=ly.cell('pt_top_wiring')
    if cell is None:
        raise ValueError(f'Missing pt_top_wiring in {path}')
    shapes={}
    for i in ly.layer_indexes():
        r=db.Region(cell.begin_shapes_rec(i))
        if not r.is_empty():
            info=ly.get_info(i)
            shapes[(info.layer,info.datatype)]=r.merged()
    return ly, shapes

a,ra=read(sys.argv[1])
b,rb=read(sys.argv[2])
if a.dbu!=b.dbu or not ra or not rb:
    raise ValueError('Invalid wiring control: units or empty geometry')
diff={}
for k in sorted(ra.keys()|rb.keys()):
    x=ra.get(k,db.Region())^rb.get(k,db.Region())
    diff[f'{k[0]}/{k[1]}']=dict(xor_polygons=x.count(),xor_um2=x.area()*a.dbu**2)
print(json.dumps(diff,indent=2))
sys.exit(int(any(r['xor_polygons'] for r in diff.values())))
