"""Measure route loads for the RF TX and RX decks using the v8 method."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

p=argparse.ArgumentParser(description=__doc__)
for arg in ('run','spef','output'):p.add_argument(arg,type=Path)
p.add_argument('--rx',action='store_true',help='measure the twelve LNA and receive mixer interconnects')
a=p.parse_args()
integration=Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform/integration'
nets={prefix+suffix for prefix in ['TXLO_I','TXLO_Q','TXI_','TXQ_','BBI_TX_','BBQ_TX_','TXS_','RF_TX_','DACI_','DACQ_'] for suffix in 'PN'}
if a.rx:
    nets={prefix+pol for prefix in ('RF_RX_','LNA_TANK_','LNA_SRC_','RFA_I_','RFA_Q_') for pol in 'PN'} | {'LNA_VTK','LNA_TAIL'}
def sha(f):
    with f.open('rb') as src:return hashlib.file_digest(src,'sha256').hexdigest()
text=a.spef.read_text()
unit=re.search(r'^\*C_UNIT\s+([.\d]+)\s+(FF|PF)\s*$',text,re.M|re.I)
if not unit:raise ValueError('unsupported SPEF capacitance unit')
ff=float(unit[1])*(1000 if unit[2].upper()=='PF' else 1)
names=dict(re.findall(r'^\*(\d+)\s+(\S+)\s*$',text,re.M))
caps={}
for token,val in re.findall(r'^\*D_NET\s+(\S+)\s+(\S+)\s*$',text,re.M):
    name=names[token[1:]] if token.startswith('*') else token
    if name in nets:
        if name in caps:raise ValueError('duplicate net '+name)
        caps[name]=float(val)*ff
straps=set(json.loads((a.run/'place.json').read_text())['strap_only_nets'])
if nets-caps.keys()-straps:raise ValueError(f'missing SPEF nets: {nets-caps.keys()-straps}')
with tempfile.TemporaryDirectory() as tmp:
    limits=Path(tmp)/'screen.txt'
    limits.write_text('\n'.join(f'tx 1000000 {n} m1_max=1000000 single_max=1000000' for n in sorted(nets))+'\n')
    report=Path(tmp)/'results.json'
    result=subprocess.run([sys.executable,str(integration/'assembly/route_rc_gate.py'),str(a.run),'rf','--limits',os.path.relpath(limits,integration/'chips/rf'),'--full-precision','--json',str(report)],capture_output=True,text=True)
    if not report.exists():raise ValueError(result.stderr or result.stdout)
    rows=json.loads(report.read_text())
if {r['net'] for r in rows}!=nets or any(not r['ok'] or r.get('unreached_pins') for r in rows):raise ValueError('unreached or unmeasured RF terminals')
loads={r['net']:dict(series_ohm=1.25*r['r_ohm'],total_shunt_fF=caps.get(r['net'],0),strap_only=r['net'] in straps) for r in rows}
a.output.write_text(json.dumps(dict(routed_def_sha256=sha(a.run/'route/routed.def'),spef_sha256=sha(a.spef),loads=loads),indent=2))
