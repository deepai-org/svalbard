"""Combine shielded placement, all critical RF signals, and supply trees for routing."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

p=argparse.ArgumentParser(description=__doc__)
for key in ('placement','shielded','inputs','rails','tracks','fanout','ndr_def','output'):p.add_argument(key,type=Path)
a=p.parse_args()
src=Path(__file__).parent
def run(script,*args):
    subprocess.run([sys.executable,str(src/script),*map(str,args)],check=True)
clear=json.loads((a.rails/'final-clearance.json').read_text())
if clear['findings'] or clear['checked_paths']!=sum(1 for _ in a.rails.glob('*/branch-*.json'))+10:raise ValueError('joint LO clearance is incomplete')
if json.loads((a.rails/'fixed-overlaps.json').read_text())['overlaps']:raise ValueError('fixed net overlap')
a.output.mkdir(exist_ok=False)
(a.output/'route').mkdir()
shutil.copytree(a.shielded/'lef',a.output/'lef')
for name in ('place.json','nets.json','pads.json','masters.json','floorplan.json','hookmc.txt','hookmc_n.txt','spc2.txt','spc3.txt','spc4.txt','sigw.txt','sigw_lna.txt'):
    shutil.copyfile(a.placement/name,a.output/name)
shutil.copyfile(a.shielded/'placed.gds',a.output/'placed.gds')
run('assemble_drawn.py',a.placement/'design.def',a.inputs,a.output/'supplies-signals.def','--ndr-from',a.ndr_def,'--rails',a.rails)
run('apply_lo.py',a.output/'supplies-signals.def',a.tracks,a.fanout,a.output/'design.def')
