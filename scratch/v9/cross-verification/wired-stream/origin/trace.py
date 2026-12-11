"""Trace dummy polygons overlapping protected boxes to their source cells in each stream."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib,json,sys
import klayout.db as db

def digest(path):
    with open(path,'rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def trace(path, boxes):
    layout=db.Layout()
    layout.read(path)
    top=layout.top_cell()
    counts=Counter()
    by_box={}
    for instance, master, *coords in boxes:
        bounds=db.Box(*(round(v/layout.dbu) for v in coords))
        region=db.Region(bounds)
        found=Counter()
        for layer in (22,30,34,36,42,46,81):
            index=layout.find_layer(layer,4)
            if index is None:
                continue
            it=top.begin_shapes_rec_overlapping(index,bounds)
            while not it.at_end():
                shape=it.shape()
                if not (shape.is_polygon() or shape.is_box() or shape.is_path()):
                    raise ValueError(str(shape))
                polygon=shape.polygon.transformed(it.trans())
                if not (db.Region(polygon) & region).is_empty():
                    found[(layer,it.cell().name,str(polygon))]+=1
                it.next()
        if found:
            by_box[instance]=sum(found.values())
            counts |= found
    sources=defaultdict(Counter)
    for (layer,cell,poly),n in counts.items():
        sources[cell][layer]+=n
    records=sorted((*k,v) for k,v in counts.items())
    print(json.dumps(dict(sha256=digest(path),boxes_sha256=digest('/boxes.json'),dbu=layout.dbu,
                          total=sum(counts.values()),sources=sources,by_box=by_box,
                          shapes_sha256=hashlib.sha256(json.dumps(records).encode()).hexdigest()),indent=2))
    Path('/out/'+sys.argv[1]+'.shapes').write_text(json.dumps(records))

trace('/chip.gds',json.loads(Path('/boxes.json').read_text())['boxes'])
