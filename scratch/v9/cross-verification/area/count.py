"""Count nonpositive areas on every reachable geometry layer in an input GDS."""
from collections import Counter
import hashlib,json,sys
from pathlib import Path
import klayout.db as db

def inspect(layout):
    top,=layout.top_cells()
    counts=Counter()
    findings=[]
    for li in layout.layer_indexes():
        info=layout.get_info(li)
        key=f'{info.layer}/{info.datatype}'
        shapes=top.begin_shapes_rec(li)
        shapes.shape_flags=db.Shapes.SAll-db.Shapes.STexts
        n=0
        while not shapes.at_end():
            s=shapes.shape()
            if not (s.is_box() or s.is_polygon() or s.is_simple_polygon() or s.is_path()):
                raise ValueError(str(s))
            if s.area()<=0:
                findings.append([key,shapes.cell().name,str(s.bbox())])
            n+=1
            shapes.next()
        if n:counts[key]+=n
    return dict(top=top.name,layers=counts,findings=findings)

def controls():
    layout=db.Layout()
    top=layout.create_cell('top')
    sub=layout.create_cell('wire')
    top.insert(db.CellInstArray(sub.cell_index(),db.Trans()))
    for number in (22,30,34,36,42,46,81):
        sub.shapes(layout.layer(number,4)).insert(db.Box(0,0,100,100))
    assert inspect(layout)['findings']==[]
    for number in (22,30,34,36,42,46,81):
        sub.shapes(layout.layer(number,4)).insert(db.Box(0,0,0,100))
    faults=inspect(layout)['findings']
    assert sorted(row[0] for row in faults)==sorted(f'{n}/4' for n in (22,30,34,36,42,46,81))
    return faults

if __name__=='__main__':
    seeds=controls()
    src=Path(sys.argv[1])
    with src.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
    layout=db.Layout()
    layout.read(str(src))
    result=inspect(layout)
    print(json.dumps(dict(sha256=digest,seeds=seeds,**result),indent=2,sort_keys=True))
    assert result['top']=='pt_chip_top' and not result['findings']
