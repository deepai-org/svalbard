"""Screen startup against full-RC load-step rail trajectories. No DUT feedback."""
import sys, subprocess, json, gzip, hashlib
from pathlib import Path

here=Path(__file__).resolve().parent
dest=Path(sys.argv[1]).resolve()
corner=sys.argv[2]
subprocess.run([sys.executable,'-B',str(here/'cold.py'),str(dest),corner],check=True)
rail=here/'evidence'/('r3-'+corner)
data=gzip.decompress((rail/'tran.txt.gz').read_bytes())
sha=hashlib.sha256(data).hexdigest()
assert sha==json.loads((rail/'metrics.json').read_text())['sha256']
info=json.loads((dest/'inputs.json').read_text())
info['rail_trace']=sha
info['feedback']=False
tb=dest/'tb.cir'
lines=tb.read_text().splitlines()
assert sum(l.startswith('XReg ') for l in lines)==1
out=[]
for line in lines:
    if line.startswith(('.include pt_pll_vreg2','BTX ','VLOAD ')):continue
    if line.startswith('XReg '):
        for name,col in [('tx',2),('rx',3)]:
            out.append(f'V{name}rail {name} 0 PWL(')
            for row in data.decode().splitlines():
                terms=row.split()
                out.append(f'+ {terms[0]} {terms[col]}')
            out.append('+ )')
    else:out.append(line)
tb.write_text('\n'.join(out)+'\n')
info['load_model']=info.pop('Reg')
info['hashes'].update({f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in [Path(__file__),tb]})
(dest/'inputs.json').write_text(json.dumps(info,indent=2)+'\n')
