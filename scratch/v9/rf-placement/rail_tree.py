"""Choose short terminal pairs for a rail tree using the oriented DEF/LEF pin rectangles."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform/integration/assembly'))
from route_rc_gate import parse_def,parse_lef,pin_rects

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('run',type=Path)
parser.add_argument('net')
parser.add_argument('source')
args=parser.parse_args()
components,_=parse_def(args.run/'design.def',set())
ends=json.loads((args.run/'nets.json').read_text())[args.net]['ends']
lef=parse_lef([args.run/'lef'/(master+'.lef') for master in sorted({components[n][0] for n,p in ends})])
pins={f'{n}/{p}':pin_rects(components,lef,n,p) for n,p in ends}
if not all(pins.values()) or args.source not in pins:
    raise ValueError('missing source or physical pin')
def gap(a,b):
    return min(max(0,u-x1,x0-w)+max(0,v-y1,y0-h)
               for _,x0,y0,x1,y1 in pins[a] for _,u,v,w,h in pins[b])
reached={args.source}
branches=[]
while len(reached)<len(pins):
    distance,start,end=min((gap(a,b),a,b) for a in reached for b in pins.keys()-reached
                           if not a.startswith('antd_'))
    branches.append(dict(source=start,sink=end,gap_um=round(distance,3)))
    reached.add(end)
print(json.dumps(branches,indent=2))
