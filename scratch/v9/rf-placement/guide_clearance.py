"""Measure global guide envelopes against protected RF block/pad outlines."""
import argparse
import json
import math
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('run', type=Path)
p.add_argument('--guide-dbu-per-um',type=int,required=True)
p.add_argument('--external-only',action='store_true')
args=p.parse_args()
blocks=json.loads((args.run/'place.json').read_text())['blocks']
pads=json.loads((args.run/'pads.json').read_text())['pads']
sensitive={name:[v['bbox']] for name,v in blocks.items() if name=='qvco' or name=='lna' or name.startswith(('lna_ind','lna_deg'))}
sensitive.update({name:v['footprint'] for name,v in pads.items() if name.startswith('pad_rf_')})
def distance(a,b):
    return math.hypot(max(a[0]-b[2],b[0]-a[2],0),max(a[1]-b[3],b[1]-a[3],0))
guides={}
for line in (args.run/('lo-xt01.guide' if args.external_only else 'lo-trial.guide')).read_text().splitlines():
    fields=line.split()
    if len(fields)==1 and fields[0] not in ('(',')'):
        name=fields[0]
        guides[name]=[]
    elif len(fields)==5:
        guides[name].append([int(x)/args.guide_dbu_per_um for x in fields[:4]])
expected={p+a for p in ('LO_','LOI_') for a in ('IP','IN','QP','QN')}
if args.external_only: expected={n for n in expected if n.startswith('LO_')}
if set(guides)!=expected or any(not rs for rs in guides.values()):
    raise ValueError('Incomplete guide geometry')
result={}
for n,rs in guides.items():
    result[n]={block:round(min(distance(r,ob) for r in rs for ob in obs),3) for block,obs in sensitive.items()}
print(json.dumps(dict(scope='Guide envelope, no wire widths or shield geometry. LOI originates at QVCO.',minimum_distance_um=result),indent=2))
