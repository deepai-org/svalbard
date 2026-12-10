"""Compare protected fixed routes before and after an OpenROAD stage."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform/integration/assembly'))
from route_rc_gate import parse_def

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('before',type=Path)
p.add_argument('after',type=Path)
p.add_argument('names',nargs='+')
a=p.parse_args()

def read(path):
    text=path.read_text().split('\nNETS ',1)[1].split('\nEND NETS',1)[0]
    _,routes=parse_def(path,set(a.names))
    wanted=set(a.names)
    statuses={}
    for entry in re.finditer(r'(?m)^[ \t]*- (\S+)\s+([^;]+);',text):
        name=entry[1]
        if name in wanted:
            if name in statuses:raise ValueError(f'duplicate DEF net {name}')
            statuses[name]=re.findall(r'\+ (ROUTED|FIXED|COVER)\b',entry[2])
    return routes,statuses

def wires(route):
    return Counter((ln,min(a,b),max(a,b),width) for ln,a,b,width in route['segs'])

before,bstatus=read(a.before)
after,astatus=read(a.after)
report={}
for name in a.names:
    if name not in before or name not in after:
        raise ValueError(f'missing net {name}')
    b,c=before[name],after[name]
    if bstatus[name]!=['FIXED']:raise ValueError(f'reference lacks a fixed path on {name}')
    vb,vc=Counter(b['vias']),Counter(c['vias'])
    wb,wc=wires(b),wires(c)
    report[name]=dict(status=astatus[name],lost_segments=(wb-wc).total(),added_segments=(wc-wb).total(),
                      lost_vias=(vb-vc).total(),added_vias=(vc-vb).total(),
                      same_terminals=Counter(b['conn'])==Counter(c['conn']),same_ndr=b['rule']==c['rule'])
print(json.dumps(report,indent=2))
sys.exit(any(r['status']!=['FIXED'] or not r['same_terminals'] or not r['same_ndr'] or
             any(r[k] for k in ('lost_segments','added_segments','lost_vias','added_vias')) for r in report.values()))
