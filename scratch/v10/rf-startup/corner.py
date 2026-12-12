"""Set the C6 diagnostic rails to published RF regulator load-point values."""
import sys,subprocess,json,hashlib
from pathlib import Path
here=Path(__file__).resolve().parent
out=Path(sys.argv[1]).resolve()
corner=sys.argv[2]
lib,temp,vin,group={'tt':('typical',27,3.3,'core64'),'ss':('ss',32,3.5,'extra16'),'ff':('ff',22,3.3,'extra16')}[corner]
rail=here.parents[1]/'v6/vreg2/tim40_r3_rc.json'
r=json.loads(rail.read_text())[group]['r3_rf']['a_startup'][f'{corner}_{vin:.2f}V']
subprocess.run([sys.executable,str(here/'ring.py'),str(out)],check=True)
p=out/'tb.cir'
s=p.read_text().replace('typical',lib).replace('temp=27',f'temp={temp}').replace('3.3',str(vin)).replace('VREG vreg 0 2.95',f"VREG vreg 0 {r['vout_cdr_ss_v']}").replace('PLL tt','PLL '+corner)
p.write_text(s)
inp=out/'inputs.json'
info=json.loads(inp.read_text())
info.update(corner=corner,supply_V=vin,regulated_V=r['vout_cdr_ss_v'],temp_C=temp)
for f in (p,rail,Path(__file__)):
 info['hashes'][str(f)]=hashlib.sha256(f.read_bytes()).hexdigest()
inp.write_text(json.dumps(info,indent=2))
