"""Replace the regular DEF route of a two-terminal signal with a drawn fixed path."""
import argparse
import json
import re
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('source',type=Path)
p.add_argument('path_json',type=Path)
p.add_argument('output',type=Path)
args=p.parse_args()
if args.source.resolve()==args.output.resolve():p.error('output must be distinct')
s=args.source.read_text()
r=json.loads(args.path_json.read_text())
n=r['net']; ports=r['terminals']; path=r['path']
sections=re.split(r'(?m)^(NETS \d+ ;\s*$|END NETS\s*$)',s)
if len(sections)!=5:raise ValueError('expected a single regular NETS section')
def update(match):
    block=match.group()
    head=re.split(r'\s+\+\s+(?:ROUTED|FIXED|COVER)\b',block,1)[0].rstrip('; \t\n')
    if sorted(re.findall(r'\(\s*(\S+)\s+(\S+)\s*\)',head))!=sorted(tuple(e) for e in ports):
        raise ValueError('terminal list differs')
    rule='SIGW_LNA' if n.startswith('LNA_') else 'SIGW'
    if 'NONDEFAULTRULE' in head and not re.search(r'NONDEFAULTRULE '+rule+r'\b',head):
        raise ValueError('unexpected NDR')
    if 'NONDEFAULTRULE' not in head: head+=' + NONDEFAULTRULE '+rule
    if not re.search(r'(?m)^\s*- '+rule+r'\s*$',sections[0]):raise ValueError('missing NDR declaration')
    wires=[]
    for (a,x,y),(b,u,v) in zip(path,path[1:]):
        x,y,u,v=[round(t*1000) for t in (x,y,u,v)]
        if a==b and (x==u) != (y==v):
            body=f'{a} ( {x} {y} ) ( {u} {v} )'
        elif (x,y)==(u,v) and abs(int(a[-1])-int(b[-1]))==1:
            body=f'{a} ( {x} {y} ) HMC_Via{min(a[-1],b[-1])}_2X2'
        else:raise ValueError('invalid path step')
        wires.append(('      + FIXED ' if not wires else '      NEW ')+body)
    return head+'\n'+'\n'.join(wires)+' ;'
sections[2],count=re.subn(r'(?ms)^\s*- '+re.escape(n)+r'\s+.*?;[ \t]*$',update,sections[2])
if count!=1:raise ValueError(f'net matched {count} times')
args.output.write_text(''.join(sections))
