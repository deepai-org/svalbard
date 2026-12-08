import sys,os,json
os.environ['SVALBARD_PAD_IMAGE']='svalbard/librelane-gf180-guarded:2026.11'
os.environ['SVALBARD_MAGIC_TIMEOUT_S']='300'
sys.path.insert(0,'/home/ubuntu/svalbard-v6a-tb/projects/programmable_transceiver_platform/analog/pads')
from pathlib import Path
import termination_buffer_array_layout as T
nf=int(sys.argv[1]); work=Path(sys.argv[2]).resolve(); work.mkdir(parents=True,exist_ok=True)
pins,bbox,strap=T.strapped(work,f'pcarr{nf}' + (f'w{sys.argv[3]}' if len(sys.argv)>3 else ''),T.pcell_cmd('pfet_03v3',float(sys.argv[3]) if len(sys.argv)>3 else 20.,.28,nf),nf,power=True)
json.dump(dict(pins=pins,bbox=bbox,strap=strap),open(work/(f'pcarr{nf}' + (f'w{sys.argv[3]}' if len(sys.argv)>3 else '') + '.json'),'w'),indent=1);print(pins,bbox,strap)
