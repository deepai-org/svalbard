"""Materialize the RF LO candidate into an isolated copy of the released run and assembly."""
import argparse
import json
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('released_floorplan',type=Path)
p.add_argument('isolated_run',type=Path)
p.add_argument('isolated_assembly',type=Path)
args=p.parse_args()
if args.released_floorplan.resolve().parent==args.isolated_run.resolve():
    p.error('supply an isolated run directory')
cluster=json.loads(Path(__file__).with_name('cluster.json').read_text())
fp=json.loads(args.released_floorplan.read_text())
for name,move in cluster['moves'].items():
    b=fp['blocks'][name]
    l,d,r,t=b['rect']
    translated=[round(v+move['dx' if i%2==0 else 'dy'],3) for i,v in enumerate((l,d,r,t))]
    if translated!=move['rect']:
        raise ValueError(f'{name} does not match the release input')
    b['rect']=translated
for name,orient in cluster['orientation'].items():
    fp['blocks'][name]['orient']=orient
(args.isolated_run/'floorplan.json').write_text(json.dumps(fp,indent=1))
cfg=cluster['island']
common=args.isolated_assembly/'common.py'
patch='\nLO_ISLAND["rf"].update('+repr(cfg)+')\n'
if patch not in common.read_text():
    with common.open('a') as f:
        f.write(patch)
island=args.isolated_assembly/'lo_island.py'
s=island.read_text()
old='south = db.Region(db.Box(bb.left, bb.bottom - um(4), bb.right, bb.bottom))'
new='reg_bottom = um(man["blocks"][cfg["over"]]["bbox"][1])\n    south = db.Region(db.Box(bb.left, reg_bottom - um(4), bb.right, reg_bottom))'
if old not in s and new not in s:
    raise ValueError('Regulator ground tie implementation changed')
island.write_text(s.replace(old,new))
