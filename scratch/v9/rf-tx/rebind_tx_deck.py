"""Rebind the existing carrier bench's route pi elements to a measured top-level route."""
import argparse
import json
from pathlib import Path
import re

p=argparse.ArgumentParser(description=__doc__)
for name in ('deck','route_loads','out'):p.add_argument(name,type=Path)
a=p.parse_args()
if a.out.resolve()==a.deck.resolve():p.error('output must be distinct')
data=json.loads(a.route_loads.read_text())
loads=data['loads']
nets={n for n in loads if not n.startswith(('DACI_','DACQ_'))}
source=a.deck.read_text()
if set(re.findall(r'^R_(\S+)\s',source,re.M))!=nets:raise ValueError('carrier route elements differ from measured net set')
for net in sorted(nets):
    row=loads[net]
    resist=re.compile(r'^R_'+net+r'\s+(\S+)\s+(\S+)\s+\S+\s*$',re.M)
    match=resist.search(source)
    if not match:raise ValueError(net)
    x,y=match.groups()
    source=re.sub(r'^C[12]_'+net+r'[^\n]*\n','',source,flags=re.M)
    element=f"R_{net} {x} {y} {row['series_ohm']:.10g}"
    if row['total_shunt_fF']:
        half=row['total_shunt_fF']*.5e-15
        element+=f'\nC1_{net} {x} 0 {half:.10g}\nC2_{net} {y} 0 {half:.10g}'
    source,n=resist.subn(element+'\n',source);assert n==1
a.out.write_text(source)
