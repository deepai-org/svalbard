"""Static commutated mixer transfer from released PEX and local resistor/tail sizing trials."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

import numpy as np

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('run',type=Path)
a=parser.parse_args()
v8=Path(__file__).resolve().parents[2]/'v8/rf-chain/tx-settling/tx-0.4.sp'
base=v8.read_text()
header=base[:base.index('.include ',base.index('.options'))]
source=Path(re.search(r'^\.include (.*txmix_i\.spice)$',base,re.M)[1])
original=source.read_text()
result={}
for length,tail in [(2.4,1),(3.6,1),(4.8,1),(2.4,2),(3.6,2),(4.8,2)]:
    work=a.run.resolve()/f'l{length}-m{tail}'
    work.mkdir(exist_ok=True,parents=True)
    net,n=re.subn(r'(X\d+ src_[pn]\.t\d+ src_[pn]\.t\d+ VSS\.t\d+ ppolyf_u_1k r_width=4u r_length=)2.4u',rf'\g<1>{length}u',original)
    if n!=1: raise ValueError(f'Found {n} degeneration resistors')
    pat=r'(?m)^(X\d+ (?:src_[pn]\.t\d+|VSS\.t\d+) vbt\.t\d+ (?:src_[pn]\.t\d+|VSS\.t\d+) VSS\.t\d+ nfet_03v3 [^\n]+ w=19u l=1u)$'
    net,n=re.subn(pat,rf'\1 m={tail}',net)
    if n!=10: raise ValueError(f'Found {n} tail fingers')
    (work/'mixer.spice').write_text(net)
    netlist=header+'''\n.include mixer.spice
VDD vdd 0 3.3
Ib 0 bias 10u
.model dclamp D(IS=1e-14)
Dcl bias vdd dclamp
Vcm cm 0 1.65
Vdiff diff 0 0
Ep p cm diff 0 0.5
En n cm diff 0 -0.5
VIop op 0 2.71109
VIon on 0 2.71109
VLp lp 0 3.118459
VLn ln 0 .0638563
XMI vdd 0 p n cm cm lp ln op on bias vdd 0 0 atbb atbt pt_txmix_i
.options klu
.control
dc Vdiff -1.8 1.8 .01
let out=i(VIop)-i(VIon)
let supply=-i(VDD)-i(VIop)-i(VIon)
set wr_singlescale
wrdata sweep.dat out supply
quit
.endc
.end
'''
    (work/'dc.sp').write_text(netlist)
    with (work/'log').open('w') as log:
        subprocess.run(['ngspice','-b','dc.sp'],cwd=work,stdout=log,stderr=subprocess.STDOUT,check=True)
    v,current,supply=np.loadtxt(work/'sweep.dat').T
    if len(v)!=361: raise ValueError('Incomplete DC sweep')
    central=(v>=-.05)&(v<=.05)
    slope,off=np.polyfit(v[central],current[central],1)
    ratios={str(x):float(20*np.log10(abs((np.interp(x,v,current)-np.interp(-x,v,current))/(2*x*slope)))) for x in (.4,.7,1,1.2,1.5)}
    result[work.name]=dict(small_signal_mS=slope*1000,compression_dB=ratios,idle_mA=1000*np.interp(0,v,supply),source_sha256=hashlib.sha256(original.encode()).hexdigest())
print(json.dumps(result,indent=2))
