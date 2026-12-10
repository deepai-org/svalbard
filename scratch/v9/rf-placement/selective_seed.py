"""Clear every displaced regular route and freeze the remaining routes in a trial DEF."""
import argparse
import json
import re
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('source',type=Path)
p.add_argument('intersections',type=Path)
p.add_argument('directory',type=Path)
a=p.parse_args()
data=json.loads(a.intersections.read_text())
crossings=data['positive_area_crossings']
clear=set().union(*map(set,crossings.values()))
if clear & set(crossings):
    raise ValueError('drawn rails overlap each other')
parts=re.split(r'(?m)^(NETS \d+ ;\s*$|END NETS\s*$)',a.source.read_text())
if len(parts)!=5:raise ValueError('expected one regular NETS section')
seen=set()
frozen=[]
def edit(m):
    name,body=m.groups()
    if name in clear:
        body,n=re.subn(r'\s+\+ (?:ROUTED|FIXED|COVER)\b.+','',body,flags=re.S)
        if n!=1:raise ValueError('missing route on '+name)
        seen.add(name)
    elif re.search(r'\+ (ROUTED|FIXED)\b',body):
        body=body.replace('+ ROUTED','+ FIXED')
        frozen.append(name)
    return '- '+name+body+' ;'
parts[2]=re.sub(r'(?m)^[ \t]*- ([^\s]+)([^;]*);',edit,parts[2])
if seen!=clear:raise ValueError('unknown displaced nets')
a.directory.mkdir(exist_ok=True)
for name,items in [('reroute',seen),('frozen',frozen)]:
    (a.directory/(name+'.json')).write_text(json.dumps(sorted(items),indent=2))
(a.directory/'design.def').write_text(''.join(parts))
