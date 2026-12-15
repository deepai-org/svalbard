"""Sort whole GDS structures by name, then run the v9 fill comparison."""
from pathlib import Path
import argparse
import json
import mmap
import struct
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'v9/cross-verification'))
from fill_equivalence import scan,require


def ordered(src,dst):
    cells={}
    start=offset=0
    with src.open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as d, dst.open('xb') as out:
        while offset<len(d):
            size,tag=struct.unpack_from('>HH',d,offset)
            end=offset+size
            require(size>=4 and size%2==0 and end<=len(d),offset)
            if tag==0x0502:
                if not cells:
                    out.write(d[:offset])
                else:
                    require(offset==last,offset)
                start=offset
                require(size==28 and d[end+2:end+4]==b'\x06\x06',offset)
                name=d[end+4:end+int.from_bytes(d[end:end+2],'big')].rstrip(b'\0')
                require(name and name not in cells,name)
            elif tag==0x0700:
                cells[name]=(start,end)
                last=end
            offset=end
        require(cells and d[last:]==b'\x00\x04\x04\x00','library end')
        for name,(a,b) in sorted(cells.items()):
            out.write(d[a:b])
        out.write(d[last:])
        require(out.tell()==len(d),'size')
    return list(cells)


def compare(a,b):
    with tempfile.TemporaryDirectory() as tmp:
        x,y=Path(tmp)/'a',Path(tmp)/'b'
        p,q=ordered(a,x),ordered(b,y)
        require(sorted(p)==sorted(q),'different cell names')
        u,v=scan(x),scan(y)
        require(all(u[k]==v[k] for k in ('canonical_sha256','cells','fill_elements')),'different content')
        return dict(cells=len(p),canonical=u['canonical_sha256'],changed_positions=sum(i!=j for i,j in zip(p,q)))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('preview','release'):
        parser.add_argument(key,type=Path)
    args=parser.parse_args()
    print(json.dumps(compare(args.preview,args.release),indent=2))
