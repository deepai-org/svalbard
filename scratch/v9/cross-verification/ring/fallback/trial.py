"""Build a private unfilled CDR-only control, preserving all other GDS records."""
from pathlib import Path
import hashlib,struct,json,sys,mmap
from check import cell

def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def records(data):
 k=0; start=0; parts=[]
 while k<len(data):
  size,t=struct.unpack_from('>HH',data,k)
  assert size>=4 and size%2==0 and k+size<=len(data)
  k+=size
  assert t not in (0x0a00,0x0b00)
  if t==0x0606:start=k
  elif t==0x1100:parts.append(data[start:k]);start=k
 assert data[start:]==b'\x00\x04\x07\x00'
 return sorted(parts)

name='pt_pll_ring__ct_ring9'
core='pt_pll_ring_core__ct_ring9'
base=Path('/home/ubuntu/svalbard/scratch/release')
for chip,path in [('rf',Path('../..')),('wired',Path('/home/ubuntu/svalbard-coord/scratch/integration/v9-wired-six-a'))]:
 src=path/'chip/pt_chip_top.gds'
 donor=base/f'pt_{chip}/v8/pt_chip_top.gds'
 info=json.loads(Path(f'{chip}-raw.json').read_text())
 assert sha(src)==info['sha256'][2]
 assert sha(donor)==(donor.parent/'pt_chip_top.gds.sha256').read_text().split()[0]
 assert sha(donor).startswith({'rf':'a908d265','wired':'b13ff463'}[chip])
 a,b,orig=cell(src,name)
 replacement=cell(donor,name)[2]
 assert records(orig)==records(cell(Path('new/ring.gds'),name)[2])
 assert records(replacement)==records(cell(Path('old/ring.gds'),name)[2])
 assert records(orig)!=records(replacement)
 assert cell(src,'pt_pll_ring')[2].count(name.encode())==1
 assert name.encode() not in cell(src,'pt_pll_ring_core')[2]
 out=Path('fallback')/(chip+'-trial.gds')
 with src.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as d:
  with out.open('xb') as w:
   w.write(memoryview(d)[:a]);w.write(replacement);w.write(memoryview(d)[b:])
  with out.open('rb') as g,mmap.mmap(g.fileno(),0,access=mmap.ACCESS_READ) as test:
   assert memoryview(d)[:a]==memoryview(test)[:a]
   assert memoryview(d)[b:]==memoryview(test)[a+len(replacement):]
   first=d.find(name.encode());second=d.find(name.encode(),first+1)
   assert first>=0 and second>first and d.find(name.encode(),second+1)==-1
 assert cell(out,core)[2]==cell(src,core)[2]
 assert cell(out,name)[2]==replacement
 data=dict(chip=chip,original=sha(src),signed_v8=sha(donor),trial=sha(out),cell=name,bytes_delta=len(replacement)-len(orig),
           unchanged_tx_cell_sha256=hashlib.sha256(cell(src,core)[2]).hexdigest())
 Path('fallback',chip+'-trial.json').write_text(json.dumps(data,indent=2))
