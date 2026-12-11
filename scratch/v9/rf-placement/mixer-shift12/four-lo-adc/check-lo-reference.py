"""Validate the four LO terminal groups against the signed stream and the signed LVS declarations."""
import argparse
import collections
import json
import subprocess
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('existing_ref',type=Path);p.add_argument('signed_probes',type=Path);p.add_argument('candidate',type=Path);p.add_argument('measurements',type=Path);p.add_argument('output',type=Path)
a=p.parse_args()
def read(f):return json.loads(f.read_text())
signed=read(a.signed_probes)
names={'LOI_IN','LOI_IP','LOI_QN','LOI_QP'}
assert set(signed)==names
groups=collections.defaultdict(set)
for n,row in signed.items():
 assert len(row['pins'])==4 and row['connected'] and len(row['common'])==1
 group=tuple(row['common'][0]);assert all(len(hits)==1 and tuple(hits[0])==group for hits in row['pins'].values())
 groups[group].add(n)
bundle=Path('/home/ubuntu/svalbard/scratch/release/pt_rf/v8')
declared=[set(x.split('+')) for x in read(bundle/'lvs.json')['dc_joined_ref_nets']]
assert set(map(frozenset,groups.values()))==set(frozenset(x) for x in declared if names.intersection(x))
ref=read(a.existing_ref)
for n in names:
 # The base ADC physical extraction predates all four LO routes.
 assert n not in ref
 row=signed[n].copy()
 row['common']=[['signed-v8-lo/'+row['common'][0][0],row['common'][0][1]]]
 ref[n]=row
a.output.mkdir(exist_ok=True)
out=a.output/'combined-reference.json';out.write_text(json.dumps(ref))
subprocess.run(['python3','/tmp/v9b-integration/scratch/v9/rf-placement/mixshift12-routing/validate-pins.py',str(out),str(a.candidate),str(a.measurements),str(a.output/'terminal-audit.json')],check=True)
