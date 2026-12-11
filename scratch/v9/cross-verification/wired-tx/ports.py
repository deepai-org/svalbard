from pathlib import Path
import re,hashlib,shutil
root=Path('/home/ubuntu/svalbard-coord')
fast=root/'projects/programmable_transceiver_platform/analog/wired_tx/generated/fast'
old=Path('/home/ubuntu/svalbard/scratch/wired_tx/s16/net/pt_wiredtx8.fullfix16.rc.spice')
pattern=r'(?m)^\.subckt pt_wiredtx8(?:_flat)? [^\n]*(?:\n\+[^\n]*)*'
header=re.search(pattern,old.read_text())[0]
def pins(s):return s.replace('\n+',' ').split()[2:]
assert pins(header)==pins(re.search(pattern,(fast/'pt_wiredtx8.spice').read_text())[0])
for src,dst in [('fixed.spice','fullfix16.rc'),('xk/conly/conly.spice','conlyflat'),('xk/pt_wiredtx8/full.rc.spice','full.rc')]:
 s=Path(src).read_text()
 assert sorted(pins(re.search(pattern,s)[0]))==sorted(pins(header))
 out=Path('net/pt_wiredtx8.'+dst+'.spice')
 out.write_text(re.sub(pattern,header,s))
 print(out,hashlib.sha256(out.read_bytes()).hexdigest())
for n in ['pt_wiredtx8.spice','pt_wiredtx8.ext.spice']:
 shutil.copyfile(fast/n,Path('net')/n)
shutil.copyfile(root/'scratch/wired_tx/s16/net/check16.py','net/check16.py')
