"""Draw the four RF supply trees on the chosen placed layout, reserving earlier wires."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('run',type=Path)
p.add_argument('input_paths',type=Path)
p.add_argument('output',type=Path)
p.add_argument('--lo-control-gds',type=Path,help='reserve full-width LO clearance during the rail search')
a=p.parse_args()
scripts=Path(__file__).parent
a.output.mkdir(exist_ok=True)
nets=json.loads((a.run/'nets.json').read_text())
reserved=sorted(a.input_paths.glob('*.json'))
if len(reserved)!=10 or any('path' not in json.loads(f.read_text()) for f in reserved):
    raise ValueError('incomplete input/LNA reservations')
summary={}
for net,root in [('RAIL_rf_tx','isw_rf_tx_b/VISL'),('RAIL_rf_rx','pdn/BAR1'),('RAIL_debug','isw_debug/VISL'),('RAIL_conv','isw_conv/VISL')]:
    folder=a.output/net
    folder.mkdir(exist_ok=True)
    ends=['/'.join(e) for e in nets[net]['ends']]
    if net=='RAIL_debug':
        tree=json.loads(subprocess.check_output([sys.executable,str(scripts/'rail_tree.py'),str(a.run),net,root]))
        edges=[(e['source'],e['sink']) for e in tree]
    else:
        edges=[(root,e) for e in sorted(ends,key=lambda e:(not e.startswith('antd_'),e)) if e!=root]
    root_point=None
    routes=[]
    missing=[]
    for i,(start,end) in enumerate(edges,1):
        file=folder/f'branch-{i}.json'
        if net=='RAIL_debug' and start=='iso_lo_obs/VDD':
            start,end=end,start
        shared=net in ('RAIL_rf_tx','RAIL_rf_rx','RAIL_conv')
        trials=(.5,.25) if net=='RAIL_rf_tx' or 'iso_lo_obs' in end else (1,.5)
        for pitch in trials:
            args=[sys.executable,str(scripts/'draw_signal.py'),str(a.run),net,'--source',start,
                  '--sink',end,'--pitch',str(pitch),'--margin','110']
            if a.lo_control_gds:args+=['--lo-control-gds',str(a.lo_control_gds)]
            if shared and root_point:
                args+=['--source-point',*map(str,root_point)]
            elif not end.startswith('antd_'):
                args+=['--align-sink']
            with file.open('w') as out:
                rc=subprocess.run([*args,'--reserved',*map(str,reserved)],stdout=out).returncode
            r=json.loads(file.read_text())
            if not rc and 'path' in r:
                if shared:
                    if root_point and root_point!=r['path'][0]:raise ValueError('disconnected common root')
                    root_point=r['path'][0]
                routes.append(file)
                break
        else:missing.append([start,end])
    summary[net]=dict(complete=len(routes)==len(ends)-1,missing=missing,root_point=root_point)
    (a.output/'status.json').write_text(json.dumps(summary,indent=2))
    # Reserve even a partial tree to expose any contention on later supplies.
    reserved+=routes
with (a.output/'fixed-overlaps.json').open('w') as out:
    subprocess.run([sys.executable,str(scripts/'fixed_overlaps.py'),*map(str,reserved)],stdout=out,check=True)
raise SystemExit(not all(s['complete'] for s in summary.values()))
