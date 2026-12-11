"""Split two RF rail branches at T junctions and bridge disjoint wires within a common pin."""
import argparse
import re
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform/integration/assembly'))
from route_rc_gate import Net, parse_def, parse_lef, pin_rects

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('run',type=Path)
p.add_argument('output',type=Path)
args=p.parse_args()
source=args.run/'design.def'
text=source.read_text()
comps,nets=parse_def(source,{'RAIL_debug','RAIL_rf_tx'})
lef=parse_lef(list((args.run/'lef').glob('*.lef')))
for name,rec in nets.items():
    graph=Net(rec)
    graph.solve()
    parent=dict.fromkeys(graph.comp)
    def root(i):
        while parent[i] is not None:i=parent[i]
        return i
    extra=[]
    for inst,pin in rec['conn']:
        for layer,x,y,X,Y in pin_rects(comps,lef,inst,pin):
            contacts=[(pt[1:],graph.comp[idx]) for pt,idx in graph.idx.items() if pt[0]==layer and
                      round(x*1000)<=pt[1]<=round(X*1000) and round(y*1000)<=pt[2]<=round(Y*1000)]
            pairs=sorted((abs(a[0]-b[0])+abs(a[1]-b[1]),a,b,i,j) for a,i in contacts for b,j in contacts if i<j)
            for _,a,b,i,j in pairs:
                if root(i)==root(j):continue
                parent[root(i)]=root(j)
                bend=(b[0],a[1])
                for u,v in [(a,bend),(bend,b)]:
                    if u!=v:extra.append(f'      NEW {layer} TAPER ( {u[0]} {u[1]} ) ( {v[0]} {v[1]} )')
    pattern=rf'(?ms)^- {name} \([^;]+?(?=\s*;)'
    body=re.search(pattern,text)[0]
    points=set(graph.idx)
    def split(m):
        layer=m[2];a,b,c,d=map(int,m.group(3,4,5,6))
        pts=sorted((x,y) for z,x,y in points if z==layer and min(a,c)<=x<=max(a,c) and min(b,d)<=y<=max(b,d))
        if (a,b)>(c,d):pts.reverse()
        if len(pts)<3:return m[0]
        return '\n'.join(f'{m[1] if i==0 else "      NEW "}{layer}{m[7] or ""} ( {u} {v} ) ( {w} {t} )' for i,((u,v),(w,t)) in enumerate(zip(pts,pts[1:])))
    # All through-junctions in this input are on regular-width segments.
    body=re.sub(r'(?m)^([ \t]*(?:\+ FIXED|NEW) )(Metal\d) \( (\d+) (\d+) \) \( (\d+) (\d+) \)([ \t]*)$',split,body)
    text=re.sub(pattern,lambda _:body+'\n'+'\n'.join(extra),text,count=1)
    print(name,len(set(map(root,graph.comp))),'wire components after on-pin bridges;',len(extra),'new segments')
args.output.write_text(text)
