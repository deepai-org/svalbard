import mmap,struct,hashlib
from pathlib import Path
def cell(p,name):
 with p.open('rb') as file,mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ) as d:
  tag=name.encode()+b'\0'*(len(name)%2)
  hdr=struct.pack('>HH',len(tag)+4,0x0606)+tag
  a=d.find(hdr)
  if a<0:return None
  assert d.find(hdr,a+1)<0 and d[a-28:a-24]==b'\0\x1c\x05\x02'
  b=a
  while b<len(d):
   size,kind=struct.unpack_from('>HH',d,b)
   assert size>=4
   b+=size
   if kind==0x0700:break
  return a,b,d[a:b]
if __name__=='__main__':
 for f in ['old/ring.gds','new/ring.gds','../../chip/pt_chip_top.gds','/home/ubuntu/svalbard-coord/scratch/integration/v9-wired-six-a/chip/pt_chip_top.gds']+['/home/ubuntu/svalbard/scratch/release/pt_'+k+'/v8/pt_chip_top.gds' for k in ('rf','wired')]:
  print(f)
  for name in ['pt_pll_ring__ct_ring9','pt_pll_ring_core__ct_ring9']:
   r=cell(Path(f),name)
   print(name, None if not r else (len(r[2]),hashlib.sha256(r[2]).hexdigest()[:12]))
