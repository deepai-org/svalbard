"""Count reachable nontext shapes by stream layer and purpose."""
import hashlib,json,sys
from collections import Counter
from pathlib import Path
import klayout.db as db

def count(path):
    with path.open('rb') as f:
        digest=hashlib.file_digest(f,'sha256').hexdigest()
    layout=db.Layout()
    layout.read(str(path))
    top,=layout.top_cells()
    assert top.name=='pt_chip_top'
    totals=Counter()
    for index in layout.layer_indexes():
        info=layout.get_info(index)
        shapes=top.begin_shapes_rec(index)
        shapes.shape_flags=db.Shapes.SAll-db.Shapes.STexts
        n=0
        while not shapes.at_end():
            n+=1
            shapes.next()
        if n:totals[f'{info.layer}/{info.datatype}']+=n
    return dict(sha256=digest,counts=totals)

print(json.dumps(dict(zip(('raw','filled'),map(count,map(Path,sys.argv[1:])),strict=True)),indent=2,sort_keys=True))
