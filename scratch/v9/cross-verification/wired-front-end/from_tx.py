"""Replay the measured v9 TX segment at the receiver test's specified bit rate."""
from pathlib import Path
import sys, json, hashlib
import route_fe
root=Path('/home/ubuntu/svalbard-coord/scratch/v6/firstlight-wired')
sys.path.insert(0,str(root))
import fl6
here=Path(__file__).resolve().parent
tx=here.parent/'tx/tx-max'
fl6.TXW['tt']=tx/'runs/v9tt/data/wave.txt'
fl6.TXJ['tt']=tx/'results/v9tt.json'
source=here/'source-v9'
source.mkdir()
fl6.H=source
def digest(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
for p,h in json.loads((tx/'inputs.json').read_text())['inputs'].items():assert digest(p)==h
files=[fl6.TXW['tt'],fl6.TXJ['tt'],tx/'inputs.json',root/'fl6.py',Path(__file__)]
hashes={str(p):digest(p) for p in files}
fl6.prep('tt')
rec=json.loads((source/'prep_tt_10cm.json').read_text())
assert rec['seg_prbs_errors']==0 and rec['tx_wave']==str(fl6.TXW['tt'])
assert hashes=={str(p):digest(p) for p in files}
(source/'inputs.json').write_text(json.dumps(hashes,indent=2))
(source/'fl6.py').symlink_to(root/'fl6.py')
route_fe.main(source,here.parent.parent/'killers/k4/wired/bootpath/spef/top_max.spef',here/'v9-max','FE_tt')
