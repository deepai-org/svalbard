"""Redraw supply branches that enter the LO clearance while preserving the other routes."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

p=argparse.ArgumentParser(description=__doc__)
for key in ('run','inputs','rails','lo_control','lo_chip','output'):p.add_argument(key,type=Path)
a=p.parse_args()
scripts=Path(__file__).parent
a.output.mkdir(exist_ok=False)
summary=json.loads((a.rails/'status.json').read_text())
if set(summary)!={'RAIL_rf_tx','RAIL_rf_rx','RAIL_debug','RAIL_conv'} or not all(r['complete'] for r in summary.values()):raise ValueError('incomplete supply trees')
inputs=sorted(a.inputs.glob('*.json'))
if len(inputs)!=10:raise ValueError('expected ten input and LNA branches')
targets={}
for net,r in summary.items():
    shutil.copytree(a.rails/net,a.output/net)
    for f in sorted((a.output/net).glob('branch-*.json')):targets[net,f.name]=f
def clearance(name):
    f=a.output/name
    with f.open('w') as log:
        subprocess.run([sys.executable,str(scripts/'lo_fixed_clearance.py'),str(a.lo_control),*map(str,inputs),*map(str,targets.values())],stdout=log)
    return json.loads(f.read_text())['findings']
before=clearance('original-clearance.json')
for key in sorted({(r['net'],r['file']) for r in before}):
    if key not in targets:raise ValueError(f'input/LNA reroute required: {key}')
    net,_=key
    f=targets[key]
    old=json.loads(f.read_text())
    start,end=['/'.join(e) for e in old['terminals']]
    reserve=[*inputs,*[other for (n,_),other in targets.items() if n!=net]]
    for pitch in dict.fromkeys((old['pitch_um'],.5,.25)):
        cmd=[sys.executable,str(scripts/'draw_signal.py'),str(a.run),net,'--source',start,'--sink',end,'--gds',str(a.lo_chip),'--lo-control-gds',str(a.lo_control),'--pitch',str(pitch),'--margin','110']
        root=summary[net]['root_point']
        if root:cmd+=['--source-point',*map(str,root)]
        elif not end.startswith('antd_'):cmd+=['--align-sink']
        result=subprocess.run([*cmd,'--reserved',*map(str,reserve)],capture_output=True,text=True)
        if result.returncode==0:
            route=json.loads(result.stdout)
            if root and route['path'][0]!=root:raise ValueError('changed root')
            f.write_text(result.stdout)
            break
    else:raise ValueError(f'could not repair {key}: {result.stderr}')
with (a.output/'fixed-overlaps.json').open('w') as out:
    subprocess.run([sys.executable,str(scripts/'fixed_overlaps.py'),*map(str,inputs),*map(str,targets.values())],stdout=out,check=True)
if clearance('final-clearance.json'):raise ValueError('clearance findings remain')
(a.output/'status.json').write_text(json.dumps(summary,indent=2))
