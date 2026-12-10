"""Join separate wire and via access points inside the eight pin rectangles reported by DRT."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform/integration/assembly'))
from route_rc_gate import parse_def, parse_lef, pin_rects

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('base',type=Path)
parser.add_argument('log',type=Path)
parser.add_argument('out',type=Path)
args=parser.parse_args()
pins=re.findall(r'INSTTERM: \(INST/CELL/TERM/NET\) (\S+) \S+ (\S+) (\S+)',args.log.read_text())
if len(set(pins))!=8: raise ValueError('Expected eight distinct unvisited pins')
comps,nets=parse_def(args.base/'design.def',{n for i,p,n in pins})
lef=parse_lef(list((args.base/'lef').glob('*.lef')))
additions=defaultdict(list)
for inst,pin,name in pins:
    route=nets[name]
    for layer,*rect in pin_rects(comps,lef,inst,pin):
        x,y,X,Y=[round(v*1000) for v in rect]
        def inside(pt): return x<=pt[0]<=X and y<=pt[1]<=Y
        contacts={pt for z,a,b,w in route['segs'] if z==layer for pt in (a,b) if inside(pt)}
        contacts.update(pt for k,pt,_,_ in route['vias'] if int(layer[-1]) in (k,k+1) and inside(pt))
        if not contacts: raise ValueError(f'No existing physical contact on {name}/{inst}/{pin}')
        # Taper to the technology width inside the terminal. Pick a point strictly inside the pin.
        center=(5*round((x+X)/10),5*round((y+Y)/10))
        for contact in sorted(contacts):
            target=center
            if contact==center and len(contacts)==1:
                target=(center[0]+min(200,(X-center[0])//2),center[1])
            bend=(target[0],contact[1])
            for a,b in ((contact,bend),(bend,target)):
                if a==b: continue
                line=f'    NEW {layer} TAPER ( {a[0]} {a[1]} ) ( {b[0]} {b[1]} )'
                if line not in additions[name]: additions[name].append(line)
text=(args.base/'design.def').read_text()
for name,lines in additions.items():
    pattern=rf'(?ms)^- {re.escape(name)} \([^;]+?(?=\s*;)'
    text,count=re.subn(pattern,lambda m:m[0]+'\n'+'\n'.join(lines),text)
    if count!=1: raise ValueError(f'Unexpected DEF count on {name}')
(args.out/'design.def').write_text(text)
(args.out/'landing-additions.json').write_text(json.dumps(additions,indent=2))
