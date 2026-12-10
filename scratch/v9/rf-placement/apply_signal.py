"""Replace the regular DEF route of a two-terminal signal with a drawn fixed path."""
import argparse
import json
import re
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('source',type=Path)
p.add_argument('path_json',type=Path)
p.add_argument('output',type=Path)
p.add_argument('--branches',type=Path,nargs='*',default=[])
args=p.parse_args()
if args.source.resolve()==args.output.resolve():p.error('output must be distinct')
s=args.source.read_text()
r=json.loads(args.path_json.read_text())
n=r['net']
ports=r.get('net_terminals',r['terminals'])
pieces=[r]+[json.loads(f.read_text()) for f in args.branches]
terminals={tuple(port) for port in ports}
if len(terminals)!=len(ports) or len(pieces)!=len(ports)-1:
    raise ValueError('expected one spanning tree of distinct net terminals')
neighbors={port:set() for port in terminals}
for branch in pieces:
    declared={tuple(port) for port in branch.get('net_terminals',branch['terminals'])}
    if branch['net']!=n or declared!=terminals:
        raise ValueError('inconsistent branch net or endpoints')
    start,end=map(tuple,branch['terminals'])
    if start==end or start not in terminals or end not in terminals:
        raise ValueError('invalid branch terminals')
    neighbors[start].add(end)
    neighbors[end].add(start)
seen=set()
todo=[tuple(ports[0])]
while todo:
    port=todo.pop()
    if port not in seen:
        seen.add(port)
        todo.extend(neighbors[port]-seen)
if seen!=terminals:raise ValueError('branches leave terminals disconnected')
steps=[(seg,i in branch.get('taper_steps',[]),i==branch.get('terminal_array_step')) for branch in pieces
       for i,seg in enumerate(zip(branch['path'],branch['path'][1:]))]
sections=re.split(r'(?m)^(NETS \d+ ;\s*$|END NETS\s*$)',s)
if len(sections)!=5:raise ValueError('expected a single regular NETS section')
def update(match):
    block=match.group()
    head=re.split(r'\s+\+\s+(?:ROUTED|FIXED|COVER)\b',block,1)[0].rstrip('; \t\n')
    if sorted(re.findall(r'\(\s*(\S+)\s+(\S+)\s*\)',head))!=sorted(tuple(e) for e in ports):
        raise ValueError('terminal list differs')
    rule='WIDE' if n.startswith('RAIL_') else ('SIGW_LNA' if n.startswith('LNA_') else 'SIGW')
    if 'NONDEFAULTRULE' in head and not re.search(r'NONDEFAULTRULE '+rule+r'\b',head):
        raise ValueError('unexpected NDR')
    if 'NONDEFAULTRULE' not in head: head+=' + NONDEFAULTRULE '+rule
    if not re.search(r'(?m)^\s*- '+rule+r'\s*$',sections[0]):raise ValueError('missing NDR declaration')
    wires=[]
    for ((a,x,y),(b,u,v)),taper,small_array in steps:
        x,y,u,v=[round(t*1000) for t in (x,y,u,v)]
        if a==b and (x==u) != (y==v):
            qualifier=' TAPER' if taper else ''
            body=f'{a}{qualifier} ( {x} {y} ) ( {u} {v} )'
        elif (x,y)==(u,v) and abs(int(a[-1])-int(b[-1]))==1:
            via=f'HMC_Via{min(a[-1],b[-1])}_2X2'
            if small_array:
                if {a,b}!={'Metal4','Metal5'} or not re.search(r'(?m)^\s*- HMC_Via4_1X2\b',sections[0]):
                    raise ValueError('the two-cut terminal array needs its Metal4/5 DEF via declaration')
                via='HMC_Via4_1X2'
            body=f'{a} ( {x} {y} ) {via}'
        else:raise ValueError('invalid path step')
        if body not in wires: wires.append(body)
    return head+'\n      + FIXED '+'\n      NEW '.join(wires)+' ;'
sections[2],count=re.subn(r'(?ms)^\s*- '+re.escape(n)+r'\s+.*?;[ \t]*$',update,sections[2])
if count!=1:raise ValueError(f'net matched {count} times')
args.output.write_text(''.join(sections))
