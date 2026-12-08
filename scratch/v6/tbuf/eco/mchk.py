import sys,os,shutil
os.environ['SVALBARD_PAD_IMAGE']='svalbard/librelane-gf180-guarded:2026.11'; os.environ['SVALBARD_MAGIC_TIMEOUT_S']='1500'
sys.path.insert(0,'/home/ubuntu/svalbard-v6a-tb/projects/programmable_transceiver_platform/analog/pads')
from pathlib import Path
from layout import magic
gds=Path(sys.argv[1]).resolve(); w=Path(sys.argv[2]).resolve(); w.mkdir(parents=True,exist_ok=True); shutil.copyfile(gds,w/'in.gds')
c=sys.argv[3] if len(sys.argv)>3 else 'buffer_compensated_flat'
(w/'check.tcl').write_text(f'crashbackups stop\ngds read in.gds\nload {c}\nselect top cell\nexpand\ndrc check\ndrc catchup\nset f [open drc.txt w]\nputs $f [drc list count total]\nclose $f\nset f [open drc-why.txt w]\nputs $f [drc listall why]\nclose $f\nextract all\next2spice lvs\next2spice -o ext.spice\nquit -noprompt\n')
magic(w,'check.tcl'); print('drc',(w/'drc.txt').read_text().strip())
