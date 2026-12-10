"""Evaluate the extracted LO interconnect capacitance matrix under quadrature excitation."""
import argparse
import json
from pathlib import Path
import re

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('spice',type=Path)
parser.add_argument('output',type=Path)
parser.add_argument('--ac-ground',nargs='*',default=[],help='additional independently verified ground terminals')
a=parser.parse_args()
phasors={'LO_IP':1,'LO_IN':-1,'LO_QP':1j,'LO_QN':-1j,'VSS':0,'VSUBS':0}
if any(n.startswith('LO_') for n in a.ac_ground):raise ValueError('signal terminal cannot be grounded')
phasors.update(dict.fromkeys(a.ac_ground,0))
nets=[n for n in phasors if n.startswith('LO_')]
eff={n:0j for n in nets}
quiet={n:0. for n in nets}
ground={n:0. for n in nets}
for line in a.spice.read_text().splitlines():
    if not line.upper().startswith('C'):continue
    _,n,m,value=line.split()
    match=re.fullmatch(r'([\d.eE+-]+)([fpnu]?)',value,re.I)
    if not match or n not in phasors or m not in phasors:raise ValueError(line)
    cap=float(match[1])*{'f':1.,'p':1e3,'n':1e6,'u':1e9,'':1e15}[match[2].lower()]
    for src,dst in ((n,m),(m,n)):
        if src not in eff:continue
        quiet[src]+=cap
        if not phasors[dst]:ground[src]+=cap
        eff[src]+=cap*(phasors[src]-phasors[dst])/phasors[src]
if not all(quiet.values()):raise ValueError('incomplete capacitance matrix')
loads={n:dict(quiet_neighbors_fF=quiet[n],to_ground_fF=ground[n],quadrature_equivalent_fF=[eff[n].real,eff[n].imag]) for n in nets}
a.output.write_text(json.dumps(loads,indent=2))
